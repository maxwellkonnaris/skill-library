"""Source-linked research metadata. File references never trigger downloads."""

import json
import posixpath
import re
from collections import defaultdict
from urllib.parse import quote, urlsplit

# Shared concepts and weights keep ranked search consistent in the browser and CLI.
PHRASES = {
    "experimental design": "experimentation",
    "design an experiment": "experimentation",
    "study design": "experimentation",
    "design experiments": "experimentation",
    "systematic review": "literature review",
    "evidence synthesis": "literature review",
    "reproduce a published analysis": "replication",
    "reproduce an analysis": "replication",
    "reproducibility": "replication",
    "independent verification": "verification",
    "second agent check": "multiagent verification",
    "independent reviewer": "verification",
    "statistical methods": "statistical analysis",
    "analyze data": "statistical analysis",
    "data analysis": "statistical analysis",
    "generate hypotheses": "hypothesis generation",
    "compare single agent and multiagent performance": "multiagent baseline",
    "single agent comparison": "baseline",
    "check my analysis": "verification",
}
TASKS = {
    "statistical",
    "analysis",
    "experimentation",
    "hypothesis",
    "generation",
    "replication",
    "literature",
    "review",
    "verification",
    "baseline",
}


def paper_args(parser):
    parser.add_argument("query", nargs="?", default="")
    parser.add_argument("--scope", choices=("all", "reviewed", "independent", "candidates"), default="all")
    parser.add_argument(
        "--measure", default="", help="Reviewed facet, e.g. Measured cost or Single-agent baseline"
    )
    parser.add_argument("--architecture", default="", help="Architecture label, e.g. Sequential")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--offset", type=int, default=0)


def find_papers(papers, query="", scope="all", limit=20, offset=0, measure="", architecture=""):
    if scope not in ("all", "reviewed", "independent", "candidates"):
        raise ValueError("Invalid paper scope")

    def matches(p):
        study = p.get("study")
        if measure and (not study or measure not in study["facets"]):
            return False
        if architecture and architecture not in p["architectures"]:
            return False
        if scope == "reviewed" and not study or scope == "candidates" and study:
            return False
        if scope == "independent" and (not study or study["type"] != "Independent report"):
            return False
        text = re.sub("[-_]+", " ", json.dumps(p, ensure_ascii=False).lower())
        return all(term in text for term in re.sub("[-_]+", " ", query.lower()).split())

    hits = [p for p in papers if matches(p)]
    offset = max(0, offset)
    return dict(total=len(hits), offset=offset, papers=hits[offset : offset + min(100, max(1, limit))])


def fields(r):
    tags = r["tags"]
    terms = [
        r["name"],
        r["repo"],
        r["path"],
        r.get("summary", ""),
        r["kind"],
        r["signal"],
        r.get("diagram", ""),
        *r.get("keywords", []),
        *[v for group in tags.values() for v in group],
        *[a[0] for a in r["roles"]],
        *[term for s in r.get("studies", []) for term in (s.get("title", ""), *s.get("facets", []))],
    ]
    if tags.get("Verification"):
        terms.append("verification")
    return re.sub("[-_]+", " ", " ".join(terms).lower())


def annotate(db, rows):
    """Resolve exact file references first, then unique basename guesses within one revision."""
    groups = defaultdict(list)
    for r in rows:
        groups[r["repo"].lower(), r["revision"]].append(r)
    files = defaultdict(set)
    for repo, rev, path in db.execute(
        "SELECT repo,revision,path FROM workflow_files WHERE status!='Flagged'"
    ):
        files[repo.lower(), rev].add(path)
    for repo, rev, path, manifest in db.execute(
        "SELECT slug,revision,path,manifest FROM skills WHERE active AND manifest IS NOT NULL"
    ):
        key = repo.lower(), rev
        if key in groups:
            for p, _ in json.loads(manifest):
                files[key].add(posixpath.join(posixpath.dirname(path), p))
    evidence = defaultdict(list)
    for source, data in db.execute("SELECT source,data FROM research_evidence ORDER BY rowid"):
        evidence[source].append(json.loads(data))
    for key, profiles in groups.items():
        paths = files[key] | {r["path"] for r in profiles}
        by_name = defaultdict(list)
        for path in sorted(paths):
            by_name[posixpath.basename(path)].append(path)
        for r in profiles:
            r["studies"] = r.get("studies", []) + evidence[r["source"]]
            r["connections"] = []
            for ref, n in r.get("references", {}).items():
                target = posixpath.normpath(posixpath.join(posixpath.dirname(r["path"]), ref))
                kind = "Explicit"
                if target not in paths:
                    candidates = by_name[posixpath.basename(ref)]
                    if len(candidates) != 1 or "/" in ref:
                        continue
                    target = candidates[0]
                    kind = "Inferred"
                if target == r["path"] or target.startswith(("../", "/")):
                    continue
                url = f"https://github.com/{r['repo']}/blob/{r['revision']}/" + quote(target)
                r["connections"].append(dict(path=target, source=url, line=n, kind=kind))
            r["searchText"] = fields(r)
            # Reward documented roles, early task declarations and implementation detail.
            r["weight"] = (
                (15 if r.get("summary") else 0)
                + (4 if r["signal"] == "Dispatch cue" else 0)
                + min(len(r["edges"]), 4)
                + min(len(r["connections"]), 3)
            )
            r["early"] = [
                k.lower() for k, n in r["tags"].get("Task", {}).items() if n <= 15 or r.get("summary")
            ]
            if r["edges"] and r["signal"] == "Dispatch cue" and r["early"]:
                r["weight"] += 4
    # Group equivalent and nearly identical profiles without hiding their sources.
    seen = defaultdict(list)
    for r in rows:
        if not r.get("fingerprint"):
            continue
        vocab = set(r.get("vocabulary", []))
        candidates = seen[re.sub(r"[^a-z0-9]", "", r["name"].lower())]
        first = next(
            (
                other
                for other, words in candidates
                if other["fingerprint"] == r["fingerprint"]
                or (len(vocab) > 60 and len(vocab & words) / len(vocab | words) >= 0.95)
            ),
            None,
        )
        if first:
            r["similarTo"] = first["source"]
            first.setdefault("alternatives", []).append(r["source"])
        else:
            candidates.append((r, vocab))


def add_evidence(db, profiles, records):
    known = {p["source"] for p in profiles}
    if not isinstance(records, list) or not records:
        raise ValueError("Expected a nonempty list of study records")
    with db:
        for item in records:
            if not isinstance(item, dict) or item.get("source") not in known:
                raise ValueError("Match a pinned workflow source in this snapshot")
            if item.get("type") not in ("Author report", "Independent report", "Local evaluation"):
                raise ValueError("Specify the type of report")
            if (
                urlsplit(str(item.get("reference", ""))).scheme != "https"
                or not urlsplit(item["reference"]).hostname
            ):
                raise ValueError("Include an HTTPS reference to the evidence")
            required = {
                "source",
                "reference",
                "type",
                "baseline",
                "metric",
                "result",
                "design",
                "cost",
                "uncertainty",
                "replication",
                "failures",
            }
            if set(item) != required or not all(
                isinstance(v, str) and 0 < len(v.strip()) <= 2000 for v in item.values()
            ):
                raise ValueError(
                    "Expected text fields "
                    + ", ".join(sorted(required))
                    + ". Use Unknown for missing information."
                )
            db.execute(
                "INSERT OR IGNORE INTO research_evidence VALUES(?,?)",
                (item["source"], json.dumps(item, sort_keys=True)),
            )


def index_text(db, index, get, limit):
    """Opt-in, local-only text index for repository-declared permissive sources."""
    if not 1 <= limit <= 4000:
        raise ValueError("Choose 1–4000 files")
    from common import scan_text
    from workflows import lines

    index.execute("CREATE VIRTUAL TABLE IF NOT EXISTS source_text USING fts5(source UNINDEXED, body)")
    indexed = {r[0] for r in index.execute("SELECT source FROM source_text")}
    candidates = db.execute("""SELECT slug,skills.revision,path,manifest FROM skills JOIN repos USING(slug)
        WHERE active AND skills.error IS NULL AND repos.error IS NULL AND json_extract(metadata,'$.license') IN ('MIT','Apache-2.0')
        AND json_extract(evaluation,'$.blocked')='[]' AND json_extract(evaluation,'$.problems')='[]'
        AND lower(coalesce(json_extract(evaluation,'$.declared_license'),'')) IN ('','mit','apache-2.0')
        ORDER BY json_extract(evaluation,'$.workflow') IS NULL,slug,path""")
    report = dict(indexed=0, skipped=0, errors=[])

    def documents():
        for repo, rev, path, manifest in candidates:
            yield repo, rev, path
            for name, _ in json.loads(manifest or "[]"):
                if (
                    name != "SKILL.md"
                    and name.lower().endswith((".md", ".rst", ".txt"))
                    and not name.startswith("/")
                    and ".." not in name.split("/")
                ):
                    yield repo, rev, posixpath.join(posixpath.dirname(path), name)

    for repo, rev, path in documents():
        source = f"https://github.com/{repo}/blob/{rev}/" + quote(path)
        if source in indexed:
            continue
        if sum((report["indexed"], report["skipped"], len(report["errors"]))) >= limit:
            break
        try:
            text = get(f"https://raw.githubusercontent.com/{repo}/{rev}/" + quote(path), True, 524288)
            if scan_text(text, True)[0]:
                report["skipped"] += 1
                continue
            with index:
                index.execute(
                    "INSERT INTO source_text VALUES(?,?)",
                    (source, "\n".join(s for _, s in lines(text, path))),
                )
            indexed.add(source)
            report["indexed"] += 1
        except (OSError, ValueError, RuntimeError) as exc:
            report["errors"].append([source, str(exc)])
    return report


QUERY = {
    "phrases": PHRASES,
    "concepts": sorted(TASKS),
    "stop": "a an the to of for in on with by at from about how why what which who where when"
    " are is were can could would do does i we me my you people using use uses used find show"
    " help workflows systems that have there please published researchers check my".split(),
    "aliases": {
        "experiments": "experimentation",
        "experiment": "experimentation",
        "analyses": "analysis",
        "statistics": "statistical",
        "reviewers": "reviewer",
        "agents": "agent",
        "hypotheses": "hypothesis",
        "generate": "generation",
        "designing": "design",
        "reproduce": "replication",
        "replicate": "replication",
        "independently": "independent",
    },
}


def related_topics(rows):
    """Associate words with tasks only when several repositories use them together."""
    seen = defaultdict(set)
    topics = defaultdict(lambda: defaultdict(set))
    for r in rows:
        repo = r["repo"].lower()
        for word in r.get("vocabulary", []):
            if len(word) < 4 or word in TASKS:
                continue
            seen[word].add(repo)
            for task in r["tags"].get("Task", {}):
                topics[word][task].add(repo)
    return {
        word: sorted(
            [
                task
                for task, repos in groups.items()
                if len(repos) >= 3 and len(repos) / len(seen[word]) >= 0.6
            ]
        )
        for word, groups in topics.items()
        if any(len(repos) >= 3 and len(repos) / len(seen[word]) >= 0.6 for repos in groups.values())
    }


def query_terms(q):
    text = re.sub(r"\b(?:multiple|multi)[\s_-]*agents?\b", "multiagent", q.lower())
    text = " ".join(re.sub(r"[-_?!,;:]+", " ", text).split())
    for phrase, canonical in QUERY["phrases"].items():
        text = re.sub(r"\b" + phrase + r"\b", canonical, text)
    words = text.split()
    return [QUERY["aliases"].get(t, t) for t in words if t not in QUERY["stop"]] or words


def repo_filter(query):
    query = query.strip().lower()
    return query[5:].strip() if query.startswith("repo:") else None


def search(rows, q="", filters=None):
    repo = repo_filter(q)
    terms = query_terms(q)

    def match(r):
        for k, value in (filters or {}).items():
            if not value:
                continue
            if k == "Role":
                options = [a[0] for a in r["roles"]]
            elif k in ("kind", "signal", "diagram"):
                options = [r.get(k)]
            else:
                options = r["tags"].get(k, {})
            if value not in options:
                return False
        if repo is not None:
            return r["repo"].lower() == repo
        haystack = r.get("searchText") or fields(r)
        return all(
            ("multi-agent" in r.get("keywords", []))
            if t == "multiagent"
            else t in haystack or (t not in TASKS and t in r.get("vocabulary", []))
            for t in terms
        )

    hits = [r for r in rows if match(r)]
    if not terms or repo is not None:
        return hits

    def rank(r):
        name = re.sub("[-_]+", " ", r["name"].lower())
        return r.get("weight", 0) + sum(
            8 * (t in name) + 6 * any(t in v for v in r.get("early", [])) for t in terms
        )

    hits.sort(key=rank, reverse=True)
    sources = {r["source"] for r in hits}
    return [r for r in hits if r.get("similarTo") not in sources]
