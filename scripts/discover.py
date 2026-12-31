"""Search GitHub for new skills and rank them by evidence of value and fit to your topics.
Writes reports/candidates.md (the issue body) and reports/candidates.json.
Never changes the library itself.

Value comes from free, independent signals: how many curated lists include a skill, stars and
forks, how often other builders copy it, mentions on Hacker News and Reddit, maintenance, and
published evidence (evidence.yaml). Fit comes from the skill's own text.

Needs a GitHub token in GITHUB_TOKEN (GitHub Actions provides one automatically).
SKILLS_SEARCH_TOKEN (a free personal access token) adds SKILL.md code search and copy counts.

Usage: python scripts/discover.py
"""

import datetime
import difflib
import json
import math
import os
import posixpath
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import yaml

sys.path.insert(0, os.path.dirname(__file__))
from common import BLOCK_TEXT, body_of, first_sentence, header_problems, parse_frontmatter  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
API = "https://api.github.com"
RAW = "https://raw.githubusercontent.com"
TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
SEARCH_TOKEN = os.environ.get("SKILLS_SEARCH_TOKEN")  # personal token, only for code search
STATE = os.path.join(ROOT, "discovery-state.json")
NOT_REPOS = {"topics", "orgs", "sponsors", "features", "marketplace", "about", "apps", "settings",
             "login", "join", "collections", "trending", "site", "contact", "pricing", "enterprise"}
LINK = re.compile(r"github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)(?:/(?:tree|blob)/[^/\s)]+/([^\s)\"'#?<>]+))?")
EXTERNAL_REF = re.compile(r"""(?<![\w/:.])\.\./[\w./-]+""")


# ---------- GitHub access ----------

def get(url, raw=False, token=None):
    """GET a URL. Returns text (raw) or parsed JSON; None on 404. Waits out rate limits once."""
    headers = {"User-Agent": "skill-library-discover", "Accept": "application/vnd.github+json"}
    token = token or TOKEN
    if token and url.startswith(API):
        headers["Authorization"] = f"Bearer {token}"
    for attempt in range(2):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as resp:
                body = resp.read().decode("utf-8", errors="replace")
                return body if raw else json.loads(body)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            reset = exc.headers.get("X-RateLimit-Reset")
            if exc.code in (403, 429) and reset and attempt == 0:
                wait = max(0, int(reset) - int(time.time())) + 2
                if wait <= 120:
                    print(f"rate limited; waiting {wait}s", file=sys.stderr)
                    time.sleep(wait)
                    continue
            print(f"skipped {url}: HTTP {exc.code}", file=sys.stderr)
            return None
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            print(f"skipped {url}: {exc}", file=sys.stderr)
            return None
    return None


# ---------- finding candidate repos ----------

def topic_words(cfg):
    return {cat: [w.lower() for w in words] for cat, words in cfg["topics"].items()}


def mentions_topic(text, topics):
    low = text.lower()
    return any(re.search(r"\b" + re.escape(w) + r"\b", low) for words in topics.values() for w in words)


def repos_from_list(list_repo, filter_by_topic, topics):
    """(repo, folder or "") pairs linked from a curated list. The folder is set when the
    link points at one skill inside a repo rather than the whole repo."""
    readme = get(f"{API}/repos/{list_repo}/readme", raw=False)
    if not readme or "download_url" not in readme:
        return []
    text = get(readme["download_url"], raw=True) or ""
    found = []
    for line in text.splitlines():
        if filter_by_topic and not mentions_topic(line, topics):
            continue
        for owner, name, path in LINK.findall(line):
            name = re.sub(r"\.git$", "", name).rstrip(".")
            repo = f"{owner}/{name}"
            if owner.lower() in NOT_REPOS or repo.lower() == list_repo.lower():
                continue
            path = urllib.parse.unquote(path).strip("/")
            if path.endswith("SKILL.md"):
                path = posixpath.dirname(path)
            found.append((repo, path))
    return list(dict.fromkeys(found))


def repos_from_search(query):
    q = urllib.parse.quote(query)
    data = get(f"{API}/search/repositories?q={q}&sort=stars&order=desc&per_page=100") or {}
    return [item["full_name"] for item in data.get("items", [])]


def repos_from_code_search(topics):
    """Repos with a SKILL.md mentioning one of your topic words. Needs SKILLS_SEARCH_TOKEN."""
    if not SEARCH_TOKEN:
        print("code search skipped: no SKILLS_SEARCH_TOKEN secret", file=sys.stderr)
        return []
    words = [w for ws in topics.values() for w in ws[:4]]
    found = []
    for w in words:
        q = urllib.parse.quote(f'filename:SKILL.md "{w}"')
        data = get(f"{API}/search/code?q={q}&per_page=100", token=SEARCH_TOKEN) or {}
        found += [item["repository"]["full_name"] for item in data.get("items", [])]
        time.sleep(7)  # code search allows about 10 requests a minute
    return list(dict.fromkeys(found))


# ---------- scoring ----------

TOOL_SIGNS = re.compile(
    r"\b(python|r|javascript|typescript) (library|package|module)\b|\blibrary\b|\bpackages?\b|\bAPIs?\b"
    r"|\bCLI\b|\bSDK\b|\bintegration\b|\bwrapper\b|\bplugin\b|\.pptx|\.docx|\.xlsx", re.IGNORECASE)


def tool_specific(name, desc, tool_keywords):
    """Name of the tool a skill is built around, or None for a tool-agnostic skill."""
    head = f"{name} {str(desc)[:160]}".lower().replace("_", "-")
    tokens = set(re.split(r"[^a-z0-9+-]+", head))
    kw = next((k for k in tool_keywords if k.lower() in tokens), None)
    if kw:
        return kw
    m = TOOL_SIGNS.search(f"{name.replace('-', ' ')} {str(desc)[:200]}")
    if m:
        return f"a specific {m.group(0).lower()}"
    if re.search(r"\(([^()]*,){2,}[^()]*\)", str(desc)) or len(re.findall(r"\([^()]{3,}\)", str(desc))) >= 2:
        return "a list of specific tools"
    return None


def relevance(name, desc, topics):
    text = f"{name.replace('-', ' ')} {desc}".lower()
    best, total, hits = None, 0, []
    for cat, words in topics.items():
        n = [w for w in words if re.search(r"\b" + re.escape(w) + r"\b", text)]
        if n:
            hits += n
            specificity = (len(n), max(len(w.split()) for w in n), sum(len(w) for w in n))
            if best is None or specificity > best[1]:
                best = (cat, specificity)
    total = min(30, 6 * len(set(hits)))
    return total, (best[0] if best else None), sorted(set(hits))


def procedure_score(body):
    steps = len(re.findall(r"^\s*(\d+\.|- \[ \])\s", body, re.MULTILINE))
    rules = len(re.findall(r"\b(must|never|always|do not|don't|before|only if|checklist|verify|check that)\b",
                           body, re.IGNORECASE))
    return min(15, round((steps + rules / 2) / 3))


def outside(skill_dir, ref):
    """True if a relative path written in SKILL.md points outside the skill's folder."""
    target = posixpath.normpath(posixpath.join(skill_dir or ".", ref))
    if target.startswith(".."):
        return True
    return bool(skill_dir) and not (target == skill_dir or target.startswith(skill_dir + "/"))


def score_skill(repo_meta, trusted, text, folder_files, skill_dir, topics, tool_keywords):
    meta = parse_frontmatter(text)
    problems = header_problems(meta)
    blocks = [label for pat, label in BLOCK_TEXT if re.search(pat, text, re.IGNORECASE)]
    out = {"problems": problems + blocks, "flags": []}
    if out["problems"]:
        return out
    name, desc = str(meta["name"]), " ".join(str(meta["description"]).split())
    out.update(name=name, description=desc)

    tool = tool_specific(name, desc, tool_keywords)
    if tool:
        out["tool"] = tool
    rel, category, hits = relevance(name, desc, topics)
    out.update(relevance=rel, category=category, matched=hits)

    stars, forks = repo_meta.get("stargazers_count", 0), repo_meta.get("forks_count", 0)
    pushed = repo_meta.get("pushed_at") or "1970-01-01T00:00:00Z"
    age = (datetime.datetime.now(datetime.timezone.utc)
           - datetime.datetime.fromisoformat(pushed.replace("Z", "+00:00"))).days
    lic = (repo_meta.get("license") or {}).get("spdx_id")
    has_lic_file = any(posixpath.basename(f).upper().startswith(("LICENSE", "LICENCE")) for f in folder_files)
    licensed = bool(lic and lic != "NOASSERTION") or has_lic_file
    if not licensed:
        if not trusted:
            out["problems"].append("no license")
            return out
        out["flags"].append("no license file found")

    lines = text.count("\n") + 1
    body = body_of(text)
    refs = [r for r in EXTERNAL_REF.findall(text) if outside(skill_dir, r)]
    scripts = [f for f in folder_files if re.search(r"\.(py|sh|js|cjs|mjs|ts|rb|r|R)$", f)]

    # Fit: how well the skill itself is made and how closely it matches your topics.
    score = 5 if re.search(r"\b(use when|use this|use for|when the user|when asked)\b", desc, re.IGNORECASE) else 0
    score += 5 if 60 <= len(desc) <= 1024 else 0
    score += 10 if lines <= 500 else (5 if lines <= 800 else 0)
    score += 0 if refs else 5
    score += procedure_score(body)
    score += rel
    out["fit"] = round(100 * score / 70)  # 70 = highest possible raw fit

    if repo_meta.get("archived"):
        out["flags"].append("archived repo")
    if lines > 500:
        out["flags"].append(f"{lines} lines")
    if refs:
        out["flags"].append("refers outside its folder")
    if scripts:
        out["flags"].append(f"{len(scripts)} script(s) to read")
    out.update(stars=stars, forks=forks, pushed=pushed[:10], age_days=age, archived=bool(repo_meta.get("archived")),
               license=lic if licensed and lic else "file in folder", lines=lines)
    return out


# ---------- value signals ----------

def step(x, cuts):
    """Points for x from a list of (threshold, points), highest threshold first."""
    return next((pts for thr, pts in cuts if x >= thr), 0)


def hn_mentions(repo):
    """Hacker News stories and comments that mention the repo (free Algolia API)."""
    q = urllib.parse.quote(f'"{repo}"')
    data = get(f"https://hn.algolia.com/api/v1/search?query={q}&hitsPerPage=0")
    return data.get("nbHits") if isinstance(data, dict) else None


def reddit_mentions(repo):
    """Reddit posts linking the repo. Reddit sometimes refuses cloud servers; then None."""
    q = urllib.parse.quote(f"url:github.com/{repo}")
    data = get(f"https://www.reddit.com/search.json?q={q}&limit=100&type=link")
    try:
        return len(data["data"]["children"])
    except (TypeError, KeyError):
        return None


def copy_count(c):
    """Other repos whose SKILL.md contains this skill's opening description words (copies).
    Needs SKILLS_SEARCH_TOKEN; None without it."""
    if not SEARCH_TOKEN:
        return None
    words = re.findall(r"[A-Za-z0-9']+", c["description"])[:8]
    if len(words) < 4:
        return None
    q = urllib.parse.quote(f'filename:SKILL.md "{" ".join(words)}"')
    data = get(f"{API}/search/code?q={q}&per_page=100", token=SEARCH_TOKEN) or {}
    time.sleep(7)  # code search allows about 10 requests a minute
    repos = {i["repository"]["full_name"].lower() for i in data.get("items", [])}
    repos.discard(c["repo"].lower())
    return len(repos)


def value_score(c):
    """0-100 from independent, free evidence that people find the skill valuable."""
    # A list that links this exact skill counts fully; one that links only its whole repo counts half.
    v = step(len(c["lists_skill"]) + 0.5 * len(c["lists_repo"]), [(3, 25), (2, 18), (1, 10), (0.5, 5)])
    v += min(15, 4 * math.log10(c["stars"] + 1)) + min(5, 2 * math.log10(c["forks"] + 1))
    v += step(c.get("copies_found") or 0, [(10, 20), (3, 14), (1, 8)])
    v += step((c.get("hn") or 0) + (c.get("reddit") or 0), [(5, 15), (2, 10), (1, 5)])
    v += 0 if c["archived"] else (10 if c["age_days"] <= 90 else (5 if c["age_days"] <= 365 else 0))
    v += 10 if (c.get("evidence") or {}).get("path") else 0
    return round(v)


# ---------- main ----------

def main():
    cfg = yaml.safe_load(open(os.path.join(ROOT, "discovery.yaml")))
    sources = yaml.safe_load(open(os.path.join(ROOT, "sources.yaml")))["skills"]
    tracked_paths = {(s["repo"].lower(), s["path"].strip("/").lstrip(".").strip("/")) for s in sources if not s.get("local")}
    tracked_names = {s["name"] for s in sources}
    tracked_desc = {}
    for n in tracked_names:
        path = os.path.join(ROOT, "skills", n, "SKILL.md")
        if os.path.exists(path):
            m = parse_frontmatter(open(path, encoding="utf-8", errors="replace").read()) or {}
            tracked_desc[n] = " ".join(str(m.get("description", "")).split())
    topics = topic_words(cfg)
    tool_keywords = [k.lower() for k in cfg.get("tool_keywords", [])]
    limits = cfg["limits"]
    trusted = list(cfg.get("watchlist", []))
    trusted_low = {r.lower() for r in trusted}
    accepted = {x.lower() for x in cfg.get("accepted_licenses", ["MIT", "Apache-2.0"])}
    ignore = {x.strip("/").lower() for x in (cfg.get("ignore") or [])}
    tracked_owner = {s["name"]: s["repo"].split("/")[0].lower() for s in sources if not s.get("local")}

    if not TOKEN:
        print("warning: no GITHUB_TOKEN set; GitHub allows only 60 API calls an hour without one", file=sys.stderr)

    # 1. Build the pool of candidate repos from every source.
    origin, listed_repo, listed_path = {}, {}, {}
    for r in trusted:
        origin.setdefault(r, "watchlist")
    for entry in cfg.get("awesome_lists", []):
        for r, path in repos_from_list(entry["repo"], entry.get("filter_by_topic", False), topics):
            origin.setdefault(r, f"listed in {entry['repo']}")
            listed_repo.setdefault(r.lower(), set()).add(entry["repo"])
            if path:
                listed_path.setdefault((r.lower(), path), set()).add(entry["repo"])
    evidence = yaml.safe_load(open(os.path.join(ROOT, "evidence.yaml"))) if os.path.exists(
        os.path.join(ROOT, "evidence.yaml")) else []
    evidence = evidence or []
    for t in cfg.get("search_topics", []):
        for r in repos_from_search(f"topic:{t}"):
            origin.setdefault(r, f"topic {t}")
    for q in cfg.get("search_queries", []):
        for r in repos_from_search(q):
            origin.setdefault(r, f"search: {q}")
    if cfg.get("code_search"):
        for r in repos_from_code_search(topics):
            origin.setdefault(r, "SKILL.md code search")

    # 2. Pick this week's repos: watchlist, then never-seen, then the longest unchecked.
    state = json.load(open(STATE)) if os.path.exists(STATE) else {}
    shown = state.setdefault("__shown__", {})  # skills already listed in an earlier issue
    today = datetime.date.today().isoformat()
    others = sorted((r for r in origin if r.lower() not in trusted_low), key=lambda r: state.get(r.lower(), ""))
    repos = (trusted + others)[: limits["max_repos"]]
    never_seen = sum(1 for r in origin if r.lower() not in state)
    print(f"pool: {len(origin)} repos ({never_seen} never inspected); inspecting {len(repos)}", file=sys.stderr)

    trusted_skill_names, candidates, rejected, tool_only, other_trusted = {}, [], [], [], []
    inspected = 0
    for repo in repos:
        if repo.lower() in ignore:
            continue
        meta = get(f"{API}/repos/{repo}")
        if not meta:
            continue
        if meta.get("fork"):
            state[repo.lower()] = today
            continue
        full = meta["full_name"]
        is_trusted = full.lower() in trusted_low
        branch = meta.get("default_branch", "main")
        tree = get(f"{API}/repos/{full}/git/trees/{urllib.parse.quote(branch)}?recursive=1") or {}
        if not tree or tree.get("truncated"):
            continue
        inspected += 1
        state[repo.lower()] = today
        paths = [t["path"] for t in tree.get("tree", []) if t.get("type") == "blob"]
        skill_dirs = [posixpath.dirname(p) for p in paths if posixpath.basename(p) == "SKILL.md"]
        single_skill_repo = len(skill_dirs) == 1  # a list linking the repo is linking this one skill
        skill_dirs = [d for d in skill_dirs if (full.lower(), d) not in tracked_paths][: limits["max_skills_per_repo"]]

        lookalike = None
        if not is_trusted:
            for t in trusted:
                if difflib.SequenceMatcher(None, full.split("/")[1].lower(), t.split("/")[1].lower()).ratio() >= 0.85:
                    lookalike = t
        for d in skill_dirs:
            folder_name = posixpath.basename(d) or full.split("/")[1]
            kw = tool_specific(folder_name, "", tool_keywords)
            link = f"https://github.com/{full}/tree/{branch}/{d}" if d else f"https://github.com/{full}"
            if kw:
                tool_only.append({"name": folder_name, "repo": full, "link": link, "tool": kw})
                continue
            raw_path = "/".join(urllib.parse.quote(p) for p in f"{d}/SKILL.md".strip("/").split("/"))
            text = get(f"{RAW}/{full}/{urllib.parse.quote(branch)}/{raw_path}", raw=True)
            if not text:
                continue
            files = [p for p in paths if p.startswith(d + "/")] if d else paths
            res = score_skill(meta, is_trusted, text, files, d, topics, tool_keywords)
            res.update(repo=full, path=d, link=link, origin=origin.get(repo, ""))
            if not res["problems"]:
                # A list counts if it links this skill's folder, or the repo as a whole.
                res["lists_skill"] = sorted(listed_path.get((full.lower(), d), set())
                                            | (listed_repo.get(full.lower(), set()) if single_skill_repo else set()))
                res["lists_repo"] = sorted(listed_repo.get(full.lower(), set()) - set(res["lists_skill"]))
                res["evidence"] = next((e for e in evidence if e["repo"].lower() == full.lower()
                                        and (not e.get("path") or e["path"].strip("/") == d)), None)
            if res["problems"]:
                rejected.append(res)
                continue
            key = f"{full}/{d}".strip("/").lower()
            if key in ignore:
                continue
            res["key"] = key
            repo_lic = ((meta.get("license") or {}).get("spdx_id") or "").lower()
            if repo_lic not in accepted:
                res["problems"].append(f"license {repo_lic or 'missing'} is not one your sync accepts")
                rejected.append(res)
                continue
            if is_trusted:
                trusted_skill_names[res["name"]] = full
            if res.get("tool"):
                tool_only.append({"name": res["name"], "repo": full, "link": link, "tool": res["tool"]})
                continue
            if lookalike:
                res["flags"].append(f"possible lookalike of {lookalike}")
            if res["name"] in tracked_names:
                if (tracked_desc.get(res["name"]) == res["description"]
                        or tracked_owner.get(res["name"]) == full.split("/")[0].lower()):
                    continue  # a copy or sibling version of a skill you already have
                res["flags"].append("same name as a skill you track")
            if not is_trusted and res["name"] in trusted_skill_names:
                res["flags"].append(f"same name as a watchlist skill in {trusted_skill_names[res['name']]}")
            if res["relevance"] == 0:
                if is_trusted:
                    other_trusted.append(res)
                continue
            candidates.append(res)

    # One row per skill: identical name + description in several repos keeps the copy with the
    # most stars; the others count toward its copies.
    best = {}
    for c in candidates:
        key = (c["name"], c["description"][:200])
        if key in best:
            keep, drop = (c, best[key]) if c["stars"] > best[key]["stars"] else (best[key], c)
            keep["copies_in_pool"] = best[key].get("copies_in_pool", 0) + 1
            keep["lists_skill"] = sorted(set(keep["lists_skill"]) | set(drop["lists_skill"]))
            keep["lists_repo"] = sorted((set(keep["lists_repo"]) | set(drop["lists_repo"])) - set(keep["lists_skill"]))
            best[key] = keep
        else:
            best[key] = c
    pool_ranked = [c for c in best.values() if c["fit"] >= limits["min_fit"]
                   and len(c["matched"]) >= limits.get("min_topic_words", 2)]

    # Cheap value signals first, then the slower ones (copies, HN, Reddit) for the front-runners.
    for c in pool_ranked:
        c["copies_found"] = c.get("copies_in_pool", 0)
        c["value"] = value_score(c)
    pool_ranked.sort(key=lambda c: -(0.6 * c["value"] + 0.4 * c["fit"]))
    for c in pool_ranked[: limits["enrich"]]:
        found = copy_count(c)
        if found is not None:
            c["copies_found"] = max(c["copies_found"], found)
        c["hn"], c["reddit"] = hn_mentions(c["repo"]), reddit_mentions(c["repo"])
        c["value"] = value_score(c)
    for c in pool_ranked:
        c["overall"] = round(0.6 * c["value"] + 0.4 * c["fit"])
    ranked = sorted(pool_ranked, key=lambda c: -c["overall"])

    def has_evidence(c):
        return bool(c["lists_skill"] or c.get("copies_found") or c.get("hn") or c.get("reddit")
                    or (c.get("evidence") or {}).get("path") or c["stars"] >= limits["min_stars"])

    skipped = {"shown before": 0, "no outside evidence": 0, "repo limit": 0, "topic limit": 0}
    per_repo, per_topic, listed = {}, {}, []
    for c in ranked:
        if c["key"] in shown:
            skipped["shown before"] += 1
        elif not has_evidence(c):
            skipped["no outside evidence"] += 1
        elif per_repo.get(c["repo"], 0) >= limits["per_repo"]:
            skipped["repo limit"] += 1
        elif per_topic.get(c["category"], 0) >= limits["per_topic"]:
            skipped["topic limit"] += 1
        else:
            listed.append(c)
            per_repo[c["repo"]] = per_repo.get(c["repo"], 0) + 1
            per_topic[c["category"]] = per_topic.get(c["category"], 0) + 1
    for c in listed:
        shown[c["key"]] = today

    os.makedirs(os.path.join(ROOT, "reports"), exist_ok=True)
    json.dump({"listed": listed, "rejected": rejected, "tool_specific": tool_only, "other_trusted": other_trusted},
              open(os.path.join(ROOT, "reports", "candidates.json"), "w"), indent=2)
    with open(STATE, "w") as fh:
        json.dump(dict(sorted(state.items())), fh, indent=0)
        fh.write("\n")
    pool = {"size": len(origin), "never_seen": sum(1 for r in origin if r.lower() not in state)}
    write_issue(listed, rejected, tool_only, other_trusted, inspected, len(ranked), pool, skipped,
                list(topics))
    print(f"{len(listed)} candidates listed; {len(rejected)} rejected; {len(tool_only)} tool-specific", file=sys.stderr)


def cell(text, limit=180):
    return first_sentence(text, limit).replace("|", "/").replace("\n", " ")


def write_issue(listed, rejected, tool_only, other_trusted, n_repos, n_ranked, pool, skipped, topic_order):
    today = datetime.date.today().isoformat()
    L = [f"Discovery run, {today}: {n_repos} of {pool['size']} candidate repos inspected "
         f"({pool['never_seen']} not yet inspected; they come first next run). "
         f"Of {n_ranked} relevant skills, {len(listed)} were shortlisted. "
         "Nothing has been added to the library.", "",
         "Each pick has an external signal, a repository reporting MIT or Apache-2.0, and has not "
         "appeared in an earlier issue. Verify the actual folder license during sync.", "",
         "**To add one:** paste its snippet into `sources.yaml` and commit. **To never see one again:** add its "
         "`owner/repo/path` (or just `owner/repo`) under `ignore:` in `discovery.yaml`.", ""]
    for topic in topic_order + [None]:
        picks = [c for c in listed if c["category"] == topic]
        if not picks:
            continue
        L += [f"### {topic or 'Other'}", ""]
        for c in picks:
            ev = []
            if c["lists_skill"]:
                ev.append(f"in {len(c['lists_skill'])} curated list{'s' if len(c['lists_skill']) != 1 else ''}")
            if c["lists_repo"]:
                ev.append(f"repo in {len(c['lists_repo'])} list{'s' if len(c['lists_repo']) != 1 else ''}")
            ev.append(f"★{c['stars']}")
            if c.get("copies_found"):
                ev.append(f"copied in {c['copies_found']} repos")
            if c.get("hn"):
                ev.append(f"HN {c['hn']}")
            if c.get("reddit"):
                ev.append(f"Reddit {c['reddit']}")
            if c.get("evidence"):
                label = "skill study" if c["evidence"].get("path") else "collection study"
                ev.append(f"[{label}]({c['evidence'].get('url', c['link'])})")
            ev.append(f"updated {c['pushed']}")
            flags = f" Flags: {'; '.join(c['flags'])}." if c["flags"] else ""
            L += [f"- **[`{c['name']}`]({c['link']})** ({c['repo']}) — value {c['value']}, fit {c['fit']}. "
                  f"{cell(c['description'], 220)}",
                  f"  Evidence: {' · '.join(ev)}.{flags}",
                  "  ```yaml",
                  f"  - name: {c['name']}",
                  f"    repo: {c['repo']}",
                  f"    path: {c['path'] or '.'}",
                  f"    category: {c['category'] or 'Other'}",
                  "  ```"]
        L.append("")
    left_out = ", ".join(f"{v} {k}" for k, v in skipped.items() if v)
    L += ["---", "",
          f"**Left out this run:** {left_out or 'none'}; {len(tool_only)} tool-specific; {len(rejected)} rejected "
          f"(broken, unsafe or incompatible license); {len(other_trusted)} watchlist skills outside your topics. "
          "Full details are in this run's `candidates` artifact (Actions › Discover skills › latest run)."]
    text = "\n".join(L) + "\n"
    open(os.path.join(ROOT, "reports", "candidates.md"), "w").write(text)


if __name__ == "__main__":
    main()
