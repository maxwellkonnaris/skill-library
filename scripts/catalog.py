"""Index public SKILL.md files as untrusted data. Never import or execute them."""

import argparse
import csv
import datetime as dt
import hashlib
import itertools
import json
import math
import os
import posixpath
import re
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse as url
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml
import app_index
import bundles
import git_reader
import publications
import ranking
import research
import trending
import value
import workflows
from value import original_path

from common import CODE_EXT, body_of, header_problems, index_license_fields, parse_frontmatter, scan_text
from discover import API, RAW, LINK, NOT_REPOS, relevance, tool_specific

ROOT = Path(__file__).resolve().parents[1]
SLUG = git_reader.SLUG
VERSION = 1


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="microseconds")


def digest(data):
    return hashlib.sha256(data.encode()).hexdigest()


def database(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.executescript("""
    CREATE TABLE IF NOT EXISTS repos (
        slug TEXT PRIMARY KEY COLLATE NOCASE, origins TEXT, checked TEXT, revision TEXT,
        metadata TEXT, error TEXT, attempted TEXT);
    CREATE TABLE IF NOT EXISTS skills (
        id TEXT PRIMARY KEY, slug TEXT COLLATE NOCASE, path TEXT, revision TEXT, blob TEXT,
        manifest TEXT, first_seen TEXT, last_seen TEXT, active INTEGER, error TEXT, evaluation TEXT);
    CREATE INDEX IF NOT EXISTS by_repo ON skills(slug,active);
    CREATE TABLE IF NOT EXISTS history (
        id TEXT, observed TEXT, revision TEXT, event TEXT, data TEXT, PRIMARY KEY(id, observed, event));
    CREATE TABLE IF NOT EXISTS runs(started TEXT PRIMARY KEY, finished TEXT, summary TEXT);
    CREATE TABLE IF NOT EXISTS trends (
        day TEXT, period TEXT, source TEXT, observed TEXT, items TEXT, PRIMARY KEY(day,period));
    CREATE TABLE IF NOT EXISTS trials(trial TEXT PRIMARY KEY, id TEXT, blob TEXT, data TEXT);
    CREATE TABLE IF NOT EXISTS research_evidence(source TEXT, data TEXT, PRIMARY KEY(source,data));
    CREATE TABLE IF NOT EXISTS workflow_files (
        repo TEXT COLLATE NOCASE, revision TEXT, path TEXT, version INTEGER, data TEXT, status TEXT,
        PRIMARY KEY(repo,path));
    """)
    publications.initialize(db, workflows.guides())
    return db


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def get(address, raw=False, limit=None):
    page = address in trending.PAGES.values()
    if not page and (
        url.urlsplit(address).netloc not in ("api.github.com", "raw.githubusercontent.com")
        or not address.startswith("https://")
    ):
        raise ValueError("unexpected source")
    headers = {"User-Agent": "skill-library-catalog", "Accept": "application/vnd.github+json"}
    if page:
        headers.update({"Accept": "text/html", "Accept-Language": "en"})
    token = os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN")
    if token and address.startswith(API + "/"):
        headers["Authorization"] = "Bearer " + token
    limit = limit or (git_reader.FILE_LIMIT if raw else 16000000)
    for attempt in range(2):
        try:
            with urllib.request.build_opener(NoRedirect).open(
                urllib.request.Request(address, headers=headers), timeout=15
            ) as res:
                data = res.read(limit + 1)
                if len(data) > limit:
                    raise ValueError("size limit")
                if raw == "blob":
                    return data
                return data.decode("utf-8-sig") if raw else json.loads(data)
        except urllib.error.HTTPError as exc:
            if exc.code == 429 or exc.code == 403 and (
                exc.headers.get("Retry-After") or exc.headers.get("X-RateLimit-Remaining") == "0"
            ):
                raise RuntimeError("GitHub rate limit reached. Resume the same database later.") from exc
            if attempt or exc.code < 500:
                raise
        except OSError:
            if attempt:
                raise
        time.sleep(1)


class ReadBudget:
    """Share a deadline across crawl stages and drain successful in-flight reads."""
    API, RAW, SLUG = API, RAW, SLUG

    def __init__(self, settings):
        self.deadline = time.monotonic() + 60 * settings.get("read_minutes", 70)
        self.reason = None
        self.files_read = {"git": 0, "http": 0}
        self.git_errors = {}

    def expired(self):
        if time.monotonic() >= self.deadline:
            self.reason = self.reason or "Crawl time limit reached"
            return True
        return False

    def stopped(self):
        return bool(self.reason) or self.expired()

    def read(self, fn, *args):
        if not self.stopped():
            try:
                return fn(*args)
            except RuntimeError as exc:
                if "rate limit" not in str(exc).lower():
                    raise
                self.reason = str(exc)
        return None

    # Optional workflow and trending scans share the clock but handle their own rate limits.
    def get(self, *args):
        if self.stopped():
            raise RuntimeError(self.reason)
        return get(*args)

    def inventory(self, *args, **kwargs):
        if self.stopped():
            raise RuntimeError(self.reason)
        return inventory(*args, **kwargs)


def seed(db, cfg, explicit, errors, reads=None):
    reads = reads or ReadBudget(cfg["catalog"])
    sources = defaultdict(set)

    def add(repo, origin):
        if SLUG.fullmatch(repo) and repo.split("/")[0].lower() not in NOT_REPOS:
            sources[repo.lower()].add(origin)

    if explicit:
        for repo in explicit:
            if not SLUG.fullmatch(repo):
                raise ValueError("Expected owner/repository")
            add(repo, "manual")
    else:
        for repo in cfg["watchlist"]:
            add(repo, "watchlist")
        for entry in cfg["awesome_lists"]:
            repo = entry["repo"]
            try:
                text = reads.read(get, f"{RAW}/{repo}/HEAD/README.md", True, 4000000)
                if text is None:
                    break
                for owner, name, _ in LINK.findall(text):
                    add(owner + "/" + name.rstrip(".").removesuffix(".git"), repo)
            except (OSError, ValueError) as e:
                errors.append([repo, str(e)])
        page = (
            1
            + db.execute(
                "SELECT count(*) FROM runs WHERE json_extract(summary,'$.search_page') IS NOT NULL"
            ).fetchone()[0]
            % 10
        )
        for term in cfg["catalog"]["search"]:
            query = url.urlencode(dict(q=term + " is:public", sort="stars", per_page=100, page=page))
            try:
                data = reads.read(get, f"{API}/search/repositories?{query}")
                if data is None:
                    break
                for item in data["items"]:
                    if item.get("private") is False:
                        add(item["full_name"], term)
                if data.get("incomplete_results"):
                    errors.append([term, "partial search"])
            except (OSError, ValueError, KeyError) as e:
                errors.append([term, str(e)])
    with db:
        for slug, origins in sources.items():
            old = db.execute("SELECT origins FROM repos WHERE slug=?", (slug,)).fetchone()
            if old:
                origins.update(json.loads(old[0]))
            db.execute(
                """INSERT INTO repos(slug,origins) VALUES(?,?)
                ON CONFLICT(slug) DO UPDATE SET origins=excluded.origins""",
                (slug, json.dumps(sorted(origins))),
            )
    return sources, None if explicit else page


def inventory(slug, all_files=False):
    try:
        meta = get(f"{API}/repos/{slug}")
    except urllib.error.HTTPError as err:
        target = err.headers.get("Location", "")
        if err.code != 301 or not re.fullmatch(r"https://api[.]github[.]com/repositories/[0-9]+", target):
            raise
        meta = get(target)
    if meta.get("private") is not False or not SLUG.fullmatch(meta["full_name"]):
        raise ValueError("not a matching public repository")
    canonical = meta["full_name"]
    tree = get(f"{API}/repos/{canonical}/git/trees/HEAD?recursive=1")
    if tree.get("truncated") or not re.fullmatch("[0-9a-f]{40}", tree["sha"]):
        raise ValueError("incomplete tree")
    info = dict(
        repo=meta["full_name"],
        stars=meta.get("stargazers_count", 0),
        forks=meta.get("forks_count", 0),
        pushed=(meta.get("pushed_at") or "")[:10],
        archived=bool(meta.get("archived")),
        fork=bool(meta.get("fork")),
        parent=(meta.get("parent") or {}).get("full_name"),
        license=(meta.get("license") or {}).get("spdx_id") or "unknown",
    )
    files = {
        f["path"]: f["sha"]
        for f in tree["tree"]
        if f["type"] == "blob" and f.get("mode") not in ("120000", "160000")
    }
    if all_files:
        return info, tree["sha"], files
    groups = {p: [] for p in files if posixpath.basename(p) == "SKILL.md"}
    for path, sha in files.items():
        folder = posixpath.dirname(path)
        while True:
            parent = posixpath.join(folder, "SKILL.md")
            if parent in groups:
                groups[parent].append((posixpath.relpath(path, folder), sha))
                break
            if not folder:
                break
            folder = posixpath.dirname(folder)
    return info, tree["sha"], [(path, files[path], sorted(items)) for path, items in groups.items()]


def record(db, slug, info, rev, docs, stamp):
    if info["repo"].lower() != slug.lower():
        canonical = info["repo"].lower()
        db.execute(
            "UPDATE repos SET error=?,attempted=? WHERE slug=?", ("moved to " + canonical, stamp, slug)
        )
        db.execute(
            "INSERT OR IGNORE INTO repos(slug,origins) SELECT ?,origins FROM repos WHERE slug=?",
            (canonical, slug),
        )
        slug = canonical
    db.execute(
        "UPDATE repos SET checked=?,attempted=?,revision=?,metadata=?,error=NULL WHERE slug=?",
        (stamp, stamp, rev, json.dumps(info), slug),
    )
    old = {row["id"]: row for row in db.execute("SELECT * FROM skills WHERE slug=?", (slug,))}
    for path, blob, items in docs:
        key = slug.lower() + "/" + path
        prev = old.pop(key, None)
        manifest = json.dumps(items)
        same = prev and prev["blob"] == blob and prev["manifest"] == manifest
        if not same or not prev["active"]:
            event = "new" if not prev else ("restored" if not prev["active"] else "changed")
            db.execute(
                "INSERT INTO history VALUES(?,?,?,?,?)",
                (key, stamp, rev, event, json.dumps(dict(blob=blob, bundle=digest(manifest)))),
            )
        db.execute(
            "INSERT OR REPLACE INTO skills VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (
                key,
                slug,
                path,
                rev,
                blob,
                manifest,
                prev["first_seen"] if prev else stamp,
                stamp,
                1,
                None,
                prev["evaluation"] if same else None,
            ),
        )
    for key, prev in old.items():
        if prev["active"]:
            db.execute("UPDATE skills SET active=0 WHERE id=?", (key,))
            db.execute("INSERT INTO history VALUES(?,?,?,?,?)", (key, stamp, rev, "removed", "{}"))


def attempt(fn, *args):
    try:
        return fn(*args), None
    except (ValueError, OSError, KeyError, TypeError, RecursionError, OverflowError) as exc:
        return None, f"{type(exc).__name__}: {str(exc)[:140]}"


def optional_scan(issues, stage, scan, *args):
    """Keep optional source failures separate from the skill crawl."""
    try:
        report = scan(*args)
    except Exception as exc:
        issues[stage] = f"{type(exc).__name__}: {str(exc)[:300]}"
        return None
    if isinstance(report, dict) and report.get("errors"):
        issues[stage] = report["errors"]
    return report


def extra_scans(args):
    return (
        not args.repo and args.repos is None and args.documents is None and not getattr(args, "skills_only", False)
    )


def skill_queue(db, args, sources, budget):
    known = {r[0].lower() for r in db.execute("SELECT DISTINCT slug FROM skills WHERE active")}
    ordinary = []
    for row in db.execute("SELECT * FROM repos WHERE error IS NULL OR error NOT LIKE 'moved to %'"):
        slug = row["slug"]
        origins = json.loads(row["origins"])
        if args.repo:
            if slug not in sources:
                continue
        elif origins and slug.lower() not in known and all(o.startswith("github-trending-") for o in origins):
            continue
        ordinary.append(row)

    # Keep the original recheck order even when many repositories share a timestamp.
    refresh = []
    if not args.repo and not args.resume and budget >= 10:
        tried = sorted((r for r in ordinary if r["attempted"]), key=lambda r: r["attempted"])
        refresh = [r["slug"] for r in tried[:budget // 5]]
    ordinary.sort(
        key=lambda r: (r["attempted"] or "", "watchlist" not in json.loads(r["origins"]), digest(r["slug"]))
    )
    return list(dict.fromkeys(refresh + [r["slug"] for r in ordinary]))


def trending_queue(db, skills, cap):
    regular = {s.lower() for s in skills}
    order = trending.priority(db)
    rows = db.execute(
        """SELECT slug,attempted FROM repos WHERE origins LIKE '%github-trending-%'
        AND (error IS NULL OR error NOT LIKE 'moved to %')"""
    )
    pending = [(slug, stamp) for slug, stamp in rows if slug.lower() not in regular]
    pending.sort(key=lambda r: (r[1] or "", order.get(r[0].lower(), len(order)), digest(r[0])))
    return [slug for slug, _ in pending[:cap]]


def pending_count(db):
    return db.execute("""SELECT count(*) FROM skills s JOIN repos r USING(slug)
        WHERE s.active AND r.error IS NULL AND s.error IS NULL AND s.evaluation IS NULL""").fetchone()[0]


def crawl(db, args, cfg, reads=None):
    start, errors, issues = now(), [], {}
    settings = cfg["catalog"]
    reads = reads or ReadBudget(settings)
    sources, page = seed(db, cfg, args.repo, errors, reads) if not args.resume else ({}, None)
    budget = args.repos if args.repos is not None else settings["repositories_per_run"]
    if not args.repo and args.repos is None and args.documents != 0 and pending_count(db) > 5000:
        budget //= 10
    cap = 0 if args.repo or getattr(args, "skills_only", False) else budget // 10
    skills = skill_queue(db, args, sources, budget)
    queue = skills[:budget - cap]
    print("Seeded", len(sources), "repositories. Inspection budget", budget, "Source errors", errors, flush=True)
    counts = Counter()
    skill_repos_inspected = 0

    def inspect(batch, optional=False):
        nonlocal skill_repos_inspected

        def read(slug):
            try:
                if optional:
                    return attempt(reads.inventory, slug)
                return reads.read(attempt, inventory, slug)
            except Exception as exc:
                if not optional:
                    raise
                return None, f"{type(exc).__name__}: {str(exc)[:140]}"

        for slug, outcome in zip(batch, pool.map(read, batch)):
            if outcome is None:
                continue
            result, error = outcome
            with db:
                if error:
                    if optional:
                        issues.setdefault("trending_repositories", []).append([slug, error])
                    db.execute("UPDATE repos SET error=?,attempted=? WHERE slug=?", (error, start, slug))
                    counts["repo_errors"] += 1
                else:
                    record(db, slug, *result, start)
                    counts["inspected"] += 1
                    if not optional:
                        skill_repos_inspected += 1
                    counts["paths"] += len(result[2])
            if (counts["inspected"] + counts["repo_errors"]) % 25 == 0:
                print(dict(counts), flush=True)

    with ThreadPoolExecutor(max_workers=settings["workers"]) as pool:
        # Protect the main queue before optional requests can consume GitHub quota.
        inspect(queue)
        if extra_scans(args) and not reads.stopped():
            optional_scan(issues, "trending", trending.collect, db, reads.get, start)
        if cap and not reads.stopped():
            extra = optional_scan(issues, "trending_order", trending_queue, db, skills, cap) or []
            remaining = skills[len(queue) : budget - len(extra)]
            inspect(remaining)
            queue.extend(remaining)
            if not reads.stopped():
                inspect(extra, optional=True)
        limit = args.documents if args.documents is not None else settings["documents_per_run"]
        if limit and not reads.expired():
            scope = None
            if args.repo:
                scope = json.dumps(
                    [
                        r[0]
                        for r in db.execute(
                            "SELECT CASE WHEN error LIKE 'moved to %' THEN substr(error,10) ELSE slug END FROM repos WHERE slug IN (SELECT value FROM json_each(?))",
                            (json.dumps(queue),),
                        )
                    ]
                )
            evaluate_pending(db, cfg, pool, limit, counts, scope, issues, reads)
    if extra_scans(args) and not args.resume and not reads.stopped():
        optional_scan(issues, "papers", publications.collect, db, publications.DEFAULT_TOPIC, start)
    reads.stopped()
    summary = dict(
        counts, sources_failed=errors, discovered=len(sources), search_page=page, optional_errors=issues,
        pending=pending_count(db), stop_reason=reads.reason,
        files_read=reads.files_read, git_errors=reads.git_errors,
    )
    with db:
        db.execute("INSERT INTO runs VALUES(?,?,?)", (start, now(), json.dumps(summary)))
    print(json.dumps(summary), flush=True)
    if reads.reason:
        if not (skill_repos_inspected or counts["assessed"]):
            raise RuntimeError(f"{reads.reason}. No core reads completed.")
    elif (
        (queue and not skill_repos_inspected)
        or (errors and not sources)
        or (counts["document_errors"] and not counts["assessed"])
        or (reads.git_errors and not (counts["assessed"] or skill_repos_inspected))
    ):
        raise RuntimeError("All attempted reads failed in a crawl stage. State preserved for retry.")
    return start, summary


def checks(text, files, cfg):
    # Only scalar header fields are accepted. Parsing never follows repository links.
    meta = parse_frontmatter(text) or {}
    declared = meta.get("license", "")
    if "license" in meta and (not isinstance(declared, str) or not declared):
        declared = "Invalid license value"
    meta = {k: v for k, v in meta.items() if isinstance(k, str) and isinstance(v, str)}
    problems = header_problems(meta)
    name = meta.get("name", "")[:100].strip()
    desc = " ".join(meta.get("description", "").split())[:1024]
    body = body_of(text).strip()
    if not body:
        problems.append("empty instructions")
    blocked, warnings = scan_text(text, True)
    scripts = sorted(p for p in files if Path(p).suffix in CODE_EXT)
    links = re.findall(r"\]\(([^\s)]+)\)|`((?:scripts|references|assets)/[\w./-]+)`", body)
    refs = {
        posixpath.normpath(url.unquote(x or y).split("#")[0])
        for x, y in links
        if not re.match(r"^(?:[\w+.-]+:|#|/)", x or y)
    }
    missing = sorted(p for p in refs if p not in files and not any(f.startswith(p + "/") for f in files))
    outside = bool(re.search(r"(?<!\w)\.\./", body))
    if outside:
        warnings.append("relative path outside folder")
    if scripts:
        warnings.append("scripts present, not audited")
    criteria = {
        "usage cue": bool(
            re.search(
                r"\b(use (?:this |it )?(?:when|for|if)|when to use|when (?:asked|the user)|trigger)\b",
                desc + " " + body[:1500],
                re.I,
            )
        ),
        "ordered steps": len(re.findall(r"^\s*(?:\d+[.)]|- \[ \]|#{1,4} step \d+)", body, re.I | re.M)) >= 2,
        "example": bool(re.search(r"\b(?:example|examples|sample input)\b|\x60{3}[^\n]*\n", body, re.I)),
        "validation": bool(
            re.search(
                r"\b(?:verify|checklist|validate|verification|assert|expected result|test results)\b",
                body,
                re.I,
            )
        ),
        "output guidance": bool(
            re.search(r"\b(?:outputs?|deliverables?|return|response format|produce)\b", body, re.I)
        ),
    }
    _, category, terms = relevance(name, desc, {**cfg["topics"], **cfg["catalog"]["categories"]})
    requirements = meta.get("compatibility", "")[:400]
    portable = 100 - 40 * outside - 30 * bool(scripts) - 30 * bool(requirements or meta.get("allowed-tools"))
    issues = {}
    workflow = optional_scan(issues, "detection", workflows.detect, text) if not blocked and not problems else None
    return dict(
        version=VERSION,
        workflow_version=0 if issues else workflows.VERSION,
        workflow=workflow,
        **issues,
        name=name,
        description=desc,
        category=category or "Other",
        matched=terms,
        tool=tool_specific(name, desc, cfg["tool_keywords"]),
        requirements=requirements,
        permissions=meta.get("allowed-tools", "")[:300],
        declared_license=declared[:120],
        body_hash=digest(body) if body else None,
        criteria=criteria,
        instructions=20 * sum(criteria.values()),
        completeness=round(
            100 * (int(bool(name)) + int(bool(desc)) + int(bool(body)) + int(not missing)) / 4
        ),
        portability=portable,
        missing=missing[:30],
        scripts=scripts[:30],
        script_count=len(scripts),
        problems=problems,
        blocked=blocked,
        warnings=warnings,
        lines=len(text.splitlines()),
    )


def read_doc(row, cfg):
    address = f"{RAW}/{row['slug']}/{row['revision']}/" + url.quote(row["path"])
    data = get(address, "blob")
    text = git_reader.verify(data.encode() if isinstance(data, str) else data, row["blob"])
    return checks(text, dict(json.loads(row["manifest"])), cfg)


def evaluate_pending(db, cfg, pool, limit, counts, scope=None, issues=None, reads=None):
    reads = reads or ReadBudget(cfg["catalog"])
    db.create_function("original_path", 1, original_path, deterministic=True)
    # Round robin across repositories. Give never-attempted documents priority over retries.
    rows = db.execute(
        """WITH candidates AS (
        SELECT s.id,s.slug,s.path,s.error,EXISTS(
            SELECT 1 FROM skills o WHERE o.active AND o.id=lower(s.slug)||'/'||original_path(s.path)
        ) AS translated
        FROM skills s JOIN repos r USING(slug) WHERE s.active AND r.error IS NULL
        AND (? IS NULL OR s.slug IN (SELECT value FROM json_each(?)))
        AND (evaluation IS NULL OR json_extract(evaluation,'$.version') != ?)),
        ordered AS (SELECT *,count(*) OVER(PARTITION BY slug) AS backlog,row_number() OVER(
            PARTITION BY translated,slug ORDER BY error IS NOT NULL,path) AS position FROM candidates)
        SELECT s.*,q.backlog FROM ordered q JOIN skills s USING(id)
        ORDER BY q.translated,q.error IS NOT NULL,q.position,q.slug LIMIT ?""",
        (scope, scope, VERSION, limit),
    ).fetchall()
    print("Reading", len(rows), "documents", flush=True)
    groups = defaultdict(list)
    for row in rows:
        if row["backlog"] >= 10:
            groups[row["slug"]].append(row)
    with tempfile.TemporaryFile() as cache:
        evaluate_batches(db, cfg, pool, counts, issues, reads, rows, groups, cache)


def evaluate_batches(db, cfg, pool, counts, issues, reads, rows, groups, cache):
    cached = {}
    skipped = set()
    for batch in itertools.batched(rows, 48):
        if reads.expired():
            break
        outcomes = {}
        for row in batch:
            if reads.expired():
                break
            slug = row["slug"]
            if group := groups.pop(slug, None):
                try:
                    cached.update(git_reader.read_repo(slug, row["revision"], group, reads.deadline, cache))
                except git_reader.RevisionUnavailable:
                    reads.git_errors[slug] = "revision unavailable, using HTTP"
                except (OSError, ValueError, subprocess.CalledProcessError) as exc:
                    reads.git_errors[slug] = str(exc)[:160]
                    skipped.add(slug)
                    continue
            key = row["id"]
            if key in cached:
                value = cached.pop(key)
                if isinstance(value, str):
                    outcomes[key] = ("git", (None, value))
                else:
                    offset, size = value
                    cache.seek(offset)
                    text = cache.read(size).decode("utf-8-sig")
                    outcomes[key] = ("git", attempt(checks, text, dict(json.loads(row["manifest"])), cfg))
            elif slug not in skipped and not reads.stopped():
                outcomes[key] = ("http", pool.submit(reads.read, attempt, read_doc, row, cfg))
        with db:
            for row in batch:
                if row["id"] not in outcomes:
                    continue
                method, outcome = outcomes[row["id"]]
                if method == "http":
                    outcome = outcome.result()
                if outcome is None:
                    continue
                result, error = outcome
                if result:
                    reads.files_read[method] += 1
                if result and (issue := result.pop("detection", None)) and issues is not None:
                    issues.setdefault("workflow_detection", []).append([row["id"], issue])
                data = json.dumps(result) if result else None
                db.execute("UPDATE skills SET evaluation=?,error=? WHERE id=?", (data, error, row["id"]))
                if result:
                    db.execute(
                        "INSERT INTO history VALUES(?,?,?,?,?)",
                        (row["id"], now(), row["revision"], "assessed", data),
                    )
                counts["assessed" if result else "document_errors"] += 1
        print(dict(counts), flush=True)


def snapshot(db):
    trials = defaultdict(list)
    for trial in db.execute("SELECT * FROM trials"):
        trials[trial["id"], trial["blob"]].append(json.loads(trial["data"]))
    rows = []
    today = dt.date.today()
    for (
        r
    ) in db.execute("""SELECT s.*,r.metadata,r.origins,r.error AS stale FROM skills s JOIN repos r USING(slug)
        ORDER BY s.id"""):
        meta = json.loads(r["metadata"])
        ev = json.loads(r["evaluation"] or "{}")
        key = r["id"]
        status = (
            "removed"
            if not r["active"]
            else "stale"
            if r["stale"]
            else "unread"
            if r["error"]
            else "pending"
            if not ev
            else "flagged"
            if ev["blocked"]
            else "invalid"
            if ev["problems"]
            else "archived"
            if meta["archived"]
            else "review"
            if ev["missing"] or meta["license"] in ("unknown", "NOASSERTION")
            else "ranked"
        )
        row = dict(
            meta,
            **ev,
            id=key,
            path=r["path"],
            revision=r["revision"],
            blob=r["blob"],
            first_seen=r["first_seen"],
            last_seen=r["last_seen"],
            origins=json.loads(r["origins"]),
            status=status,
            error=r["error"] or r["stale"],
            bundle=digest(r["manifest"]),
            source=f"https://github.com/{meta['repo']}/blob/{r['revision']}/" + url.quote(r["path"]),
            score=None,
            benchmark=trials[key, r["blob"]],
        )
        row["name"] = row.get("name") or (
            r["path"].split("/")[-2] if "/" in r["path"] else meta["repo"].split("/")[-1]
        )
        row.setdefault("category", "Unclassified")
        row.setdefault("description", "")
        row.update(index_license_fields(row["license"], row.get("declared_license") or None))
        if row["license_review"]:
            row["declared_license"] = row["header_license"]
        age = (today - dt.date.fromisoformat(meta["pushed"])).days if meta["pushed"] else 100000
        row["maintenance"] = (
            0 if meta["archived"] else 100 if age <= 90 else 60 if age <= 365 else 20 if meta["pushed"] else 0
        )
        row["adoption"] = round(
            min(100, 16 * math.log10(meta["stars"] + 1) + 5 * math.log10(meta["forks"] + 1))
        )
        if status == "ranked":
            row["score"] = round(
                sum(
                    row[k] * w
                    for k, w in dict(
                        instructions=0.45,
                        completeness=0.25,
                        portability=0.10,
                        maintenance=0.10,
                        adoption=0.10,
                    ).items()
                ),
                1,
            )
        rows.append(row)
    groups = defaultdict(list)
    bodies = Counter(r.get("body_hash") for r in rows if r["status"] != "removed")
    for row in rows:
        if row["status"] != "removed":
            groups[row["bundle"]].append(row)
    for group in groups.values():
        for row in group:
            row["copies"] = len(group)
            row["shared_body"] = bodies[row["body_hash"]] if row.get("body_hash") else None
    value.annotate(rows)
    summary = dict(
        db.execute("""SELECT count(*) AS repositories,count(checked) AS inspected,
           count(CASE WHEN error NOT LIKE 'moved to %' THEN 1 END) AS repository_errors,
           count(CASE WHEN error LIKE 'moved to %' THEN 1 END) AS redirected,
           count(CASE WHEN attempted IS NULL THEN 1 END) AS queued FROM repos""").fetchone()
    )
    latest = db.execute("SELECT summary FROM runs ORDER BY started DESC LIMIT 1").fetchone()
    last_run = json.loads(latest[0]) if latest else {}
    summary["optional_errors"] = last_run.get("optional_errors", {})
    summary["stop_reason"] = last_run.get("stop_reason")
    summary["files_read"] = last_run.get("files_read", {"git": 0, "http": 0})
    summary["git_errors"] = last_run.get("git_errors", {})
    summary["pending"] = pending_count(db)
    summary["last_search_issues"] = next(
        (
            json.loads(r[0])["sources_failed"]
            for r in db.execute(
                "SELECT summary FROM runs WHERE json_extract(summary,'$.discovered')>10 ORDER BY started DESC LIMIT 1"
            )
        ),
        [],
    )
    summary.update(
        generated=now(),
        paths=sum(len(v) for v in groups.values()),
        distinct_bundles=len(groups),
        assessed=sum("version" in r and r["status"] != "removed" for r in rows),
        ranked_distinct=sum(r["score"] is not None and r["id"] == r.get("representative") for r in rows),
        status=dict(Counter(r["status"] for r in rows)),
        benchmarked=sum(bool(r["benchmark"]) for r in rows),
    )
    profiles, summary["workflows"] = workflows.snapshot(db, rows)
    trends = trending.snapshot(db, summary["generated"])
    summary["trending"] = {m: v["coverage"] for m, v in trends.items()}
    papers = publications.snapshot(db, profiles)
    summary["papers"] = dict(
        total=len(papers),
        reviewed=sum("study" in p for p in papers),
        independent=sum(p.get("study", {}).get("type") == "Independent report" for p in papers),
    )
    return {"summary": summary, "skills": rows, "workflows": profiles, "trending": trends, "papers": papers}


def search(data, query="", status="ranked", category="", copies=False, limit=20, offset=0):
    repo_only = research.repo_filter(query)
    publisher = query.strip().lower()
    direct, eligible = {}, []
    for r in data["skills"]:
        if (status != "all" and r["status"] != status) or (category and r["category"] != category):
            continue
        key = r["id"] if copies else r.get("representative", r["id"])
        repo = r.get("repo", "").lower()
        # Check the publisher before collapsing copies across unrelated repositories.
        if repo_only is not None:
            if repo_only and repo == repo_only:
                direct.setdefault(key, r)
            continue
        if publisher and publisher in (repo, repo.partition("/")[0]):
            direct.setdefault(key, r)
        if key == r["id"]:
            eligible.append(r)
    hits = list(direct.values()) + [r for r in ranking.rank(eligible, query) if r["id"] not in direct]
    if not copies:
        sources = {(r.get("repo"), r.get("path")): r for r in eligible + list(direct.values())}
        translations = defaultdict(list)
        for r in sources.values():
            if r.get("translation_of") and (r["repo"], r["translation_of"]) in sources:
                translations[r["repo"], r["translation_of"]].append(r)
        groups, seen = {}, set()
        for row in hits:
            if row.get("translation_of"):
                row = sources.get((row["repo"], row["translation_of"]), row)
            if row["id"] in seen:
                continue
            seen.add(row["id"])
            key = row["name"].lower()
            if key in groups:
                groups[key].setdefault("versions", []).append(row)
            else:
                groups[key] = row.copy()
            if versions := translations.get((row.get("repo"), row.get("path"))):
                groups[key].setdefault("versions", []).extend(versions)
        hits = list(groups.values())
    return dict(total=len(hits), offset=offset, skills=hits[offset : offset + limit])


def catalog_page(bundle):
    def read(name):
        return Path(__file__).with_name(name).read_text(encoding="utf8")

    page = read("catalog.html").replace("/* RANKING */", read("ranking.mjs"))
    page = page.replace("<!-- EXPLORER -->", read("explorer.html")).replace("<!-- STUDIO -->", read("studio.html"))
    return page.replace("__SEARCH_TERMS__", read("search_terms.json")).replace("__GZIP__", bundle)


def cell(value):
    s = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return "'" + s if s.lstrip().startswith(("=", "+", "-", "@")) or s.startswith(("\t", "\r", "\n")) else s


def export(db, directory):
    import base64
    import gzip

    data = snapshot(db)
    directory.mkdir(parents=True, exist_ok=False)
    (directory / "app-index.json.gz").write_bytes(app_index.compress(app_index.compact(data)))
    db.commit()
    with (directory / "index.sqlite3.gz").open("xb") as file:
        import tempfile

        with tempfile.TemporaryDirectory() as temp:
            backup = Path(temp) / "state.db"
            dest = sqlite3.connect(backup)
            try:
                db.backup(dest)
            finally:
                dest.close()
            with (
                gzip.GzipFile(fileobj=file, mode="wb", mtime=0, compresslevel=5) as gz,
                backup.open("rb") as source,
            ):
                while block := source.read(1024 * 1024):
                    gz.write(block)
    for name, obj in (
        ("catalog", data),
        ("summary", data["summary"]),
        ("workflows", data["workflows"]),
        ("trending", data["trending"]),
        ("papers", data["papers"]),
    ):
        (directory / f"{name}.json").write_text(
            json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf8"
        )
    with (directory / "catalog.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        fields = "name status format_check value value_reasons translation_of category repo path license declared_license header_license license_review instructions completeness portability maintenance adoption warnings blocked problems missing script_count requirements permissions copies representative shared_body benchmark first_seen last_seen revision source description".split()
        writer.writerow(["Format check" if k == "format_check" else k for k in fields])
        for row in data["skills"]:
            writer.writerow([cell(row.get(k, "")) for k in fields])
    with (directory / "history.jsonl").open("w", encoding="utf8") as f:
        for r in db.execute("SELECT * FROM history ORDER BY observed,id"):
            print(json.dumps(dict(dict(r), data=json.loads(r["data"]))), file=f)
    kit = bundles.kit()
    bundles.portable(directory / "skill-finder.pyz", kit, data["workflows"], data["papers"])
    (directory / "atlas.json").write_text(json.dumps(kit["atlas"], indent=2), encoding="utf8")
    # The full machine-readable export above keeps these per-file identifiers.
    for skill in data["skills"]:
        for field in ("blob", "body_hash", "bundle"):
            skill.pop(field, None)
    bundle = base64.b64encode(
        gzip.compress(
            json.dumps(dict(data, kit=kit), separators=(",", ":"), ensure_ascii=False).encode(),
            compresslevel=5,
            mtime=0,
        )
    ).decode()
    (directory / "Skill-Catalog.html").write_text(catalog_page(bundle), encoding="utf8")
    with (directory / "SHA256SUMS").open("x") as file:
        for path in sorted(directory.iterdir()):
            if path.name != "SHA256SUMS":
                print(hashlib.sha256(path.read_bytes()).hexdigest(), " " + path.name, file=file)
    print(json.dumps(data["summary"], indent=2))


def serve(data, port):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            parts = url.urlsplit(self.path)
            if self.headers.get("Host") not in {f"127.0.0.1:{port}", f"localhost:{port}"}:
                return self.send_error(403)
            try:
                q = dict(url.parse_qsl(parts.query, max_num_fields=12))
                if parts.path == "/v1/summary":
                    result = data["summary"]
                elif parts.path == "/v1/trending":
                    result = data["trending"].get(q["month"], {}) if "month" in q else data["trending"]
                elif parts.path == "/v1/papers":
                    result = research.find_papers(
                        data["papers"],
                        q.get("q", ""),
                        q.get("scope", "all"),
                        int(q.get("limit", 20)),
                        int(q.get("offset", 0)),
                        q.get("measure", ""),
                        q.get("architecture", ""),
                    )
                elif parts.path == "/v1/workflows":
                    offset = max(0, int(q.pop("offset", 0)))
                    limit = max(1, min(int(q.pop("limit", 20)), 100))
                    rows = workflows.search(data["workflows"], q.pop("q", ""), q)
                    result = dict(total=len(rows), offset=offset, workflows=rows[offset : offset + limit])
                elif parts.path == "/v1/skills":
                    result = search(
                        data,
                        q.get("q", ""),
                        q.get("status", "ranked"),
                        q.get("category", ""),
                        q.get("copies") == "1",
                        max(1, min(int(q.get("limit", 20)), 100)),
                        max(0, int(q.get("offset", 0))),
                    )
                else:
                    return self.send_error(404)
            except ValueError:
                return self.send_error(400)
            payload = json.dumps(result).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    print(f"http://127.0.0.1:{port}/v1/skills", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


def completion(port, model, prompt, skill, seed):
    system = "Answer the task. Give only the requested final output."
    if skill:
        system += "\nUse the following reference instructions for this task:\n" + skill
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/v1/chat/completions",
        headers={"Content-Type": "application/json"},
        data=json.dumps(
            dict(
                model=model,
                temperature=0.2,
                seed=seed,
                max_tokens=512,
                messages=[dict(role="system", content=system), dict(role="user", content=prompt)],
            )
        ).encode(),
    )
    with urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect).open(
        request, timeout=120
    ) as response:
        result = json.loads(response.read(2000000))
    if result.get("model") != model or result["choices"][0].get("finish_reason") != "stop":
        raise ValueError("Different model or incomplete answer")
    answer = result["choices"][0]["message"]["content"]
    if not isinstance(answer, str):
        raise ValueError("Expected a text response")
    return answer.strip()


def benchmark(db, args):
    row = db.execute("SELECT * FROM skills WHERE id=? AND active", (args.id,)).fetchone()
    if not row or not row["evaluation"] or json.loads(row["evaluation"])["blocked"]:
        raise ValueError("Use an assessed, unflagged skill ID")
    content = args.reviewed.read_bytes()
    if hashlib.sha1(f"blob {len(content)}\0".encode() + content).hexdigest() != row["blob"]:
        raise ValueError("Reviewed instructions differ from the indexed Git blob")
    cases = json.loads(args.cases.read_text(encoding="utf8"))
    if not isinstance(cases, list) or len(cases) < 2 or not 2 <= args.repeats <= 20:
        raise ValueError("Use at least two tasks and 2–20 repetitions")
    for case in cases:
        if not all(isinstance(case[k], str) and case[k].strip() for k in ("prompt", "expected")):
            raise ValueError("Each case needs a prompt and expected answer")
    if len({c["prompt"] for c in cases}) != len(cases):
        raise ValueError("Provide distinct tasks")
    suite = digest(json.dumps(cases, sort_keys=True))
    trial = digest(json.dumps([row["id"], row["blob"], suite, args.model, args.repeats, args.seed]))
    if db.execute("SELECT 1 FROM trials WHERE trial=?", (trial,)).fetchone():
        raise ValueError("Trial already recorded")
    paired = []
    for i, case in enumerate(cases):
        for rep in range(args.repeats):
            seed = args.seed + i * args.repeats + rep
            order = ["baseline", "skill"] if (i + rep) % 2 == 0 else ["skill", "baseline"]
            result = dict(task=i, seed=seed, first=order[0])
            for arm in order:
                output = completion(
                    args.port, args.model, case["prompt"], content.decode() if arm == "skill" else "", seed
                )
                result[arm] = output == case["expected"].strip()
            paired.append(result)
    report = dict(
        model=args.model,
        suite=suite,
        metric="exact answer after trimming",
        observed=now(),
        tasks=len(cases),
        pairs=len(paired),
        repeats=args.repeats,
        seed=args.seed,
        baseline=sum(p["baseline"] for p in paired),
        skill=sum(p["skill"] for p in paired),
        wins=sum(p["skill"] and not p["baseline"] for p in paired),
        losses=sum(p["baseline"] and not p["skill"] for p in paired),
        results=paired,
    )
    with db:
        db.execute("INSERT INTO trials VALUES(?,?,?,?)", (trial, row["id"], row["blob"], json.dumps(report)))
    print(json.dumps(report))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=ROOT / "catalog-data/index.sqlite3")
    sub = parser.add_subparsers(dest="command", required=True)
    collect = sub.add_parser(
        "discover-papers", help="Collect public metadata and unverified repository links"
    )
    collect.add_argument("topic", nargs="?", default=publications.DEFAULT_TOPIC)
    collect.add_argument("--provider", choices=tuple(publications.PROVIDERS), action="append")
    collect.add_argument("--limit", type=int, default=5, help="Records per provider (1–50)")
    collect.add_argument(
        "--pages", type=int, default=0, help="Look for more links in up to 10 arXiv HTML papers"
    )
    collect.add_argument(
        "--scan-repos", type=int, default=0, help="Statically inspect up to 10 linked GitHub repositories"
    )
    papers = sub.add_parser("papers")
    research.paper_args(papers)
    trends = sub.add_parser("trending", help="Collect GitHub Trending and queue repositories for inspection")
    trends.add_argument("--month", help="Calendar month to backfill (YYYY-MM, defaults to current UTC month)")
    scan = sub.add_parser("scan-workflows", help="Read public source files without executing them")
    scan.add_argument(
        "--refresh", action="store_true", help="Rescan pinned files from older workflow scanner versions"
    )
    scan.add_argument("--repo", action="append")
    scan.add_argument(
        "--sources", type=Path, help="JSON list of public repositories, including paper companions"
    )
    scan.add_argument("--query", help="GitHub repository search, independent of SKILL.md")
    scan.add_argument("--indexed", action="store_true", help="Backfill the existing skill snapshot")
    scan.add_argument("--documents", type=int, default=60)
    scan.add_argument("--repos", type=int, default=8)
    find = sub.add_parser("workflows")
    find.add_argument("query", nargs="?", default="")
    find.add_argument("--filter", action="append", default=[], metavar="FIELD=LABEL")
    find.add_argument("--limit", type=int, default=20)
    crawl_args = sub.add_parser("crawl")
    group = crawl_args.add_mutually_exclusive_group()
    group.add_argument("--repo", action="append", help="Only inspect this owner/repo (repeatable)")
    group.add_argument("--resume", action="store_true", help="Use existing queue without another search")
    crawl_args.add_argument("--repos", type=int)
    crawl_args.add_argument("--documents", type=int)
    crawl_args.add_argument(
        "--skills-only", action="store_true", help="Skip Trending collection and extra workflow scans"
    )
    query = sub.add_parser("search")
    query.add_argument("query", nargs="?", default="")
    query.add_argument("--category", default="")
    query.add_argument("--status", default="ranked")
    query.add_argument("--copies", action="store_true")
    query.add_argument("--limit", type=int, default=20)
    query.add_argument("--offset", type=int, default=0)
    sub.add_parser("stats")
    sub.add_parser("import-evidence").add_argument("file", type=Path)
    sub.add_parser("index-text").add_argument("--limit", type=int, default=100)
    text_query = sub.add_parser("search-text")
    text_query.add_argument("query")
    text_query.add_argument("--limit", type=int, default=20)
    sub.add_parser("export").add_argument("directory", type=Path)
    sub.add_parser("serve").add_argument("--port", type=int, default=8765)
    bench = sub.add_parser("benchmark")
    bench.add_argument("id")
    bench.add_argument("--reviewed", type=Path, required=True)
    bench.add_argument("--cases", type=Path, required=True)
    bench.add_argument("--model", required=True)
    bench.add_argument("--port", type=int, default=11434)
    bench.add_argument("--repeats", type=int, default=2)
    bench.add_argument("--seed", type=int, default=123)
    args = parser.parse_args()
    if (
        args.command not in ("crawl", "scan-workflows", "trending", "discover-papers", "papers")
        and not args.db.is_file()
    ):
        parser.error("No database. Run crawl first or provide --db.")
    args.db.parent.mkdir(parents=True, exist_ok=True)
    db = database(args.db)
    try:
        run_command(db, args, parser)
    finally:
        db.close()


def scan_repositories(db, resume, reads):
    watchlist = [
        "stanford-oval/storm",
        "langchain-ai/langgraph",
        "openai/openai-agents-python",
        "joshzyj/open-scholar-skill",
    ]
    scanned = {r[0].lower() for r in db.execute("SELECT DISTINCT repo FROM workflow_files")}
    inspected = {
        r[0].lower()
        for r in db.execute("SELECT slug FROM repos WHERE checked IS NOT NULL AND error IS NULL")
    }
    candidates = [
        r for r in trending.priority(db) if r in inspected and r not in scanned and r not in watchlist
    ]
    watchlist.extend(candidates[:2])
    return workflows.scan(
        db,
        argparse.Namespace(
            indexed=False,
            repo=watchlist,
            repos=len(watchlist) + 4,
            documents=160,
            query=None if resume else "multi-agent scientific research",
        ),
        reads,
    )


def run_command(db, args, parser):
    if args.command == "discover-papers":
        if not 0 <= args.scan_repos <= 10:
            parser.error("Choose 0–10 linked repositories")
        try:
            report = publications.collect(db, args.topic, now(), args.provider, args.limit, args.pages)
        except ValueError as exc:
            parser.error(str(exc))
        if not report["counts"]:
            print(json.dumps(report))
            parser.error("All publication sources failed. Existing records retained.")
        repos = report["repositories"][: args.scan_repos]
        if repos:
            try:
                report["scan"] = workflows.scan(
                    db,
                    argparse.Namespace(
                        repo=repos, repos=len(repos), documents=15 * len(repos), indexed=False, query=None
                    ),
                    sys.modules[__name__],
                    quiet=True,
                )
            except (OSError, RuntimeError, ValueError) as exc:
                report["errors"]["scan"] = str(exc)
        print(json.dumps(report))
    elif args.command == "papers":
        print(
            json.dumps(
                research.find_papers(
                    publications.snapshot(db, workflows.guides()),
                    args.query,
                    args.scope,
                    args.limit,
                    args.offset,
                    args.measure,
                    args.architecture,
                )
            )
        )
    elif args.command in ("index-text", "search-text"):
        index_path = args.db.with_name(args.db.name + ".text.sqlite3")
        if args.command == "search-text" and not index_path.exists():
            parser.error("Run index-text first")
        index = sqlite3.connect(index_path)
        try:
            if args.command == "index-text":
                print(json.dumps(research.index_text(db, index, get, args.limit)))
            else:
                found = index.execute(
                    "SELECT source,snippet(source_text,1,'[',']','…',20) FROM source_text WHERE source_text MATCH ? ORDER BY rank LIMIT ?",
                    (args.query, max(1, min(args.limit, 100))),
                )
                print(json.dumps([dict(source=source, passage=passage) for source, passage in found]))
        except (ValueError, sqlite3.OperationalError) as exc:
            parser.error(str(exc))
        finally:
            index.close()
    elif args.command == "import-evidence":
        try:
            research.add_evidence(
                db, snapshot(db)["workflows"], json.loads(args.file.read_text(encoding="utf8"))
            )
            print(
                json.dumps(dict(records=db.execute("SELECT count(*) FROM research_evidence").fetchone()[0]))
            )
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
    elif args.command == "trending":
        try:
            report = trending.collect(db, get, now(), args.month)
        except ValueError as exc:
            parser.error(str(exc))
        if not report["coverage"]:
            parser.error("No Trending observations for this month. Check source errors above.")
    elif args.command == "crawl":
        if min(args.repos or 0, args.documents or 0) < 0:
            parser.error("Negative limits are invalid")
        cfg = yaml.safe_load((ROOT / "discovery.yaml").read_text())
        reads = ReadBudget(cfg["catalog"])
        run = crawl(db, args, cfg, reads)
        if extra_scans(args) and not reads.stopped():
            issues = {}
            indexed = argparse.Namespace(indexed=True, repo=None, query=None, documents=4000, repos=8)
            optional_scan(issues, "workflows_indexed", workflows.scan, db, indexed, reads)
            if not reads.stopped():
                optional_scan(issues, "workflows", scan_repositories, db, args.resume, reads)
            if issues or reads.reason:
                start, summary = run
                summary["stop_reason"] = reads.reason
                summary["optional_errors"].update(issues)
                with db:
                    db.execute(
                        "UPDATE runs SET finished=?,summary=? WHERE started=?", (now(), json.dumps(summary), start)
                    )
                print(json.dumps(summary), flush=True)
    elif args.command == "scan-workflows":
        try:
            workflows.scan(db, args, sys.modules[__name__])
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
    elif args.command == "workflows":
        if any("=" not in f for f in args.filter):
            parser.error("Use --filter FIELD=LABEL")
        rows = workflows.search(
            snapshot(db)["workflows"], args.query, dict(f.split("=", 1) for f in args.filter)
        )
        print(json.dumps(dict(total=len(rows), workflows=rows[: max(0, args.limit)]), indent=2))
    elif args.command == "export":
        export(db, args.directory)
    elif args.command == "serve":
        serve(snapshot(db), args.port)
    elif args.command == "benchmark":
        benchmark(db, args)
    else:
        data = snapshot(db)
        print(
            json.dumps(
                data["summary"]
                if args.command == "stats"
                else search(
                    data, args.query, args.status, args.category, args.copies, args.limit, args.offset
                ),
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
