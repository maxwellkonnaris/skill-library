"""Static workflow discovery. Never import, execute or follow links in an upstream file."""

import json
import itertools
import posixpath
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote, urlencode

import yaml
from common import scan_text

VERSION = 3
# Values are source cues, not assertions about runtime behavior.
SIGNALS = {
    "Architecture": {
        "Single agent": r"\bsingle[- ]agent (?:mode|workflow|system|only)\b",
        "Parallel": r"\bparallel(?:ly)?\b|concurrent(?:ly)?|simultaneously",
        "Sequential": r"sequential(?:ly)?|hand.?off|one after another|depends_on",
        "Hierarchical": r"supervisor|coordinator|orchestrat\w*|lead agent|delegat\w*",
        "Adversarial": r"adversarial|red[ -]team|critic agent|devil.s advocate",
        "Consensus": r"consensus|majority vot\w*|vote aggregation",
        "Iterative": r"iterati\w*|feedback loop|repeat until|refinement loop",
    },
    "Task": {
        "Literature review": r"literature (?:review|search)|evidence synthesis|systematic review",
        "Hypothesis generation": r"hypothes(?:is|es)|hypothesi[sz]e",
        "Experimentation": r"experiment(?:s|al|ation)?|ablation",
        "Statistical analysis": r"statistic(?:s|al)|regression analysis|data analys[ie]s",
        "Peer review": r"peer review|reviewer subagent|manuscript review|meta-review",
        "Replication": r"replication|reproducibil\w*",
        "Code review": r"code review|review (?:the )?code|script audit",
        "Visualization": r"visuali[sz]ation|figure review",
    },
    "Coordination": {
        "Shared workspace": r"shared (?:memory|workspace|state|context)|blackboard",
        "Central coordinator": r"coordinator|supervisor|orchestrator|lead agent",
        "Peer exchange": r"peer.to.peer|group chat|team meeting|agent.to.agent",
        "Message passing": r"send_message|message passing|handoff|hand.off",
        "Isolated work": r"isolated (?:git )?worktree|separate context|independent context",
    },
    "Verification": {
        "Independent replication": r"independent(?:ly)? (?:replicat|reproduc)\w*",
        "Critique": r"critic agent|critique|adversarial review|reviewer subagent",
        "Held-out comparison": r"held.out (?:test|set|evaluation|comparison)",
        "Automated tests": r"automated tests?|test suite|unit tests?|pytest",
        "Verification agent": r"verification (?:sub)?agent|verifier agent",
    },
    "Human involvement": {
        "Approval required": r"require[sd]? (?:human|user) approval|wait for (?:the )?(?:user|human)",
        "Interactive": r"human.in.the.loop|interactive mode|human (?:user|researcher)",
        "Autonomous": r"fully autonomous|autonomous (?:mode|agent|workflow)|without human intervention",
    },
    "Framework": {
        k: re.escape(k)
        for k in ("Claude Code", "Codex", "LangGraph", "CrewAI", "AutoGen", "OpenAI Agents SDK", "DSPy")
    },
    "Evidence": {
        "Paper link": r"https?://(?:www\.)?(?:arxiv\.org/(?:abs|pdf)|doi\.org|nature\.com/articles|openreview\.net)/",
        "Example": r"worked example|example (?:run|notebook|output)|\.ipynb\b",
        "Benchmark": r"benchmark(?:s|ing)?",
        "Single-agent baseline": r"single.agent baseline|compared (?:to|with) (?:a )?single agent",
        "Cost control": r"matched (?:token|compute|cost) budget|equal (?:compute|token|cost) budget|cost.matched",
        "Independent reproduction": r"independently (?:reproduced|replicated)|independent reproduction",
        "Failure discussion": r"failure modes?|limitations|negative results",
    },
}
PATTERNS = [
    (group, label, re.compile(pattern, re.I))
    for group, items in SIGNALS.items()
    for label, pattern in items.items()
]
DISPATCH = re.compile(
    r"\b(?:spawn_agent|create_agent|delegate_task|dispatch_agent|agent\.run|run_agent)\s*\("
    r"|\b(?:spawn|launch|dispatch|delegate|assign|deploy|invoke|start|run)(?:s|ing|ed)?\b"
    r".{0,85}?\b(?:sub[- ]?agents?|agents?|reviewers?|workers?|executors?)\b"
    r"|\b(?:sub[- ]?agents?|agents?)\b.{0,38}\b(?:spawned|dispatched|launched)\b",
    re.I,
)
MENTION = re.compile(
    r"\b(?:multi[- ]?agents?|sub[- ]?agents?|agent teams?|parallel agents?|"
    r"agents in parallel|team of agents|agentic workflow|agent orchestration|"
    r"agent framework|multiple (?:llm )?agents?|agent swarm|crewAI|langgraph)\b",
    re.I,
)
NEGATIVE = re.compile(r"\b(?:no|never|avoid|without|cannot|can't|not|don't|won't|disabled|forbid\w*)\b", re.I)
ROLE = re.compile(
    r"\b(coordinator|supervisor|orchestrator|statistician|analyst|researcher|"
    r"executor|implementer|reviewer|critic|planner|verifier|moderator|scientist|"
    r"developer|writer|editor|investigator|auditor|worker|coder|validator)s?\b",
    re.I,
)
LABEL = r"[a-zA-Z][\w-]{1,38}"
EDGE = re.compile(
    rf"""["']?({LABEL})["']?\s*(?:--?>|→|=>|\bhands? off to\b|\bdelegates? to\b)\s*["']?({LABEL})""", re.I
)
CODE_EDGE = re.compile(rf"""add_edge\(\s*["']({LABEL})["']\s*,\s*["']({LABEL})["']""")
NAMED = re.compile(
    rf"""(?:^[-* ]*(?:role|agent|name)\s*[:=]|spawn_agent\(\s*(?:name\s*=\s*)?)\s*["']?({LABEL})["']?\s*(?:[,)]|$)""",
    re.I,
)
FIELD = re.compile(
    r"^[-# ]*(instructions?|prompt|responsibilities|description|goal|inputs?|outputs?|expected_output|tools|allowed-tools|dependencies|depends_on|context)\s*[:=]",
    re.I,
)
SPAWN = re.compile(rf"""spawn_agent\(\s*(?:(?:task_name|name|role)\s*=\s*)?["']({LABEL})["']""", re.I)
DEFINES = re.compile(rf"""^(?:[- ]*|#+\s*)(?:agent|role|name)\s*[:=]\s*["']?({LABEL})["']?\s*$""", re.I)
DEPENDENCY = re.compile(r"^(depends_on|handoffs?)\s*[:=]\s*\[?([\w ,'\"-]+)\]?\s*$", re.I)


def kind(path):
    p = path.lower()
    if posixpath.basename(p) == "skill.md":
        return "Skill"
    if p.endswith(".ipynb"):
        return "Notebook"
    if re.search(r"benchmarks?|/evals?/|evaluation", p):
        return "Benchmark"
    if "prompt" in p:
        return "Prompt"
    if re.search(
        r"(?:^|/)(?:agents?|roles?|personas?)/|\.agent\.|(?:^|/)agents?\.(?:ya?ml|toml|json|md|py|ts)$", p
    ):
        return "Agent definition"
    if re.search(r"(?:^|/)(?:papers?|publications?|citation)[./_-]", p):
        return "Paper companion"
    if re.search(r"workflow|orchestrat|crew|graph|pipeline|team|coordinat|(?:^|/)tasks\.ya?ml", p):
        return "Workflow"
    if posixpath.basename(p).startswith("readme"):
        return "Framework guide"
    return "Supporting file"


def candidates(tree):
    priority = [
        "Framework guide",
        "Workflow",
        "Agent definition",
        "Skill",
        "Notebook",
        "Benchmark",
        "Prompt",
        "Paper companion",
        "Supporting file",
    ]
    paths = []
    for p in tree:
        if re.search(r"(^|/)(\.github|vendor|node_modules|dist|\.venv|build|tests?)(/|$)|__init__\.py$", p):
            continue
        if not re.search(r"\.(?:mdx?|rst|txt|toml|ya?ml|json|py|ts|js|ipynb|cff)$", p, re.I):
            continue
        k = kind(p)
        if k == "Supporting file" and not re.search(
            r"agents?|examples?|references?|scripts?|tools?|research", p, re.I
        ):
            continue
        paths.append((priority.index(k), p.count("/"), p))
    # Interleave file types so large prompt or agent directories cannot starve notebooks.
    seen = Counter()
    order = []
    for index, depth, path in sorted(paths):
        order.append((seen[index], index, depth, path))
        seen[index] += 1
    return [p for _, _, _, p in sorted(order)]


def lines(text, path):
    if not path.endswith(".ipynb"):
        yield from enumerate(text.splitlines(), 1)
        return
    # Never index notebook results, attachments or metadata. Anchor by cell ordinal.
    for n, cell in enumerate(json.loads(text)["cells"], 1):
        if cell.get("cell_type") in ("code", "markdown"):
            for line in "".join(cell["source"]).splitlines():
                yield n, line


def detect(text, path="SKILL.md"):
    category = kind(path)
    tags, roles, edges = {}, {}, {}
    dispatch = mention = single = current = None
    pointers = {}
    named_edges = {}
    content = list(lines(text, path))
    if not content:
        return None
    for n, raw in content:
        line = raw[:1800].replace("*", "").replace("\x60", "").strip()
        if NEGATIVE.search(line):
            continue
        action = DISPATCH.search(line)
        if action and not dispatch:
            dispatch = n
        if not mention and MENTION.search(line):
            mention = n
        if not single and re.search(SIGNALS["Architecture"]["Single agent"], line, re.I):
            single = n
        if action or re.search(r"\b(?:agent|role|subagent|team|agents|subagents)\b", line, re.I):
            for role in ROLE.findall(line):
                roles.setdefault(role.title(), n)
        named = NAMED.search(line)
        if named and (category == "Agent definition" or line.lower().startswith("role")):
            roles.setdefault(named[1].title(), n)
        if category in ("Agent definition", "Workflow") and (definition := DEFINES.match(line)):
            current = definition[1].title()
            roles.setdefault(current, n)
        if current and (field := FIELD.match(line)):
            pointers.setdefault(current, {}).setdefault(field[1].lower(), n)
        if current and (dep := DEPENDENCY.match(line)):
            for token in dep[2].split(",")[:12]:
                target = token.strip(" '\"").title()
                if re.fullmatch(LABEL, target) and target != current:
                    key = (target, current) if dep[1].lower() == "depends_on" else (current, target)
                    named_edges.setdefault(key, n)
        if spawn := SPAWN.search(line):
            named_edges.setdefault((current or "Caller", spawn[1].title()), n)
        for a, b in CODE_EDGE.findall(line) + EDGE.findall(line):
            if a.lower() == b.lower():
                continue
            if (
                not (ROLE.fullmatch(a) and ROLE.fullmatch(b))
                and "add_edge(" not in line
                and not (category == "Workflow" and any("agent" in term.lower() for term in (a, b)))
            ):
                continue
            if len(edges) >= 16:
                break
            roles.setdefault(a.title(), n)
            roles.setdefault(b.title(), n)
            edges.setdefault((a.title(), b.title()), n)
    for (a, b), n in named_edges.items():
        if len(edges) >= 16:
            break
        roles.setdefault(a, n)
        roles.setdefault(b, n)
        edges.setdefault((a, b), n)
    if not (
        dispatch
        or mention
        or single
        or edges
        or category == "Agent definition"
        or (
            category != "Skill"
            and re.search(r"\bagents?\b", " ".join(line for _, line in content)[:3000], re.I)
            and category in ("Benchmark", "Prompt", "Notebook", "Paper companion", "Workflow")
        )
    ):
        return None
    for n, raw in content:
        line = raw[:1800]
        if NEGATIVE.search(line):
            continue
        for group, label, pattern in PATTERNS:
            if label not in tags.get(group, {}) and pattern.search(line):
                tags.setdefault(group, {})[label] = n
    if edges:
        tags.setdefault("Coordination", {})["Explicit links"] = next(iter(edges.values()))
    if len(tags.get("Architecture", {})) > 1 and "Single agent" not in tags["Architecture"]:
        tags["Architecture"]["Hybrid"] = max(tags["Architecture"].values())
    return dict(
        signal="Dispatch cue" if dispatch else "Link cue" if edges else "Mention" if mention else "Resource",
        pointers={k: v for k, v in pointers.items() if k in list(roles)[:40]},
        line=dispatch or next(iter(edges.values()), None) or mention or single or 1,
        tags=tags,
        roles=[[label, n] for label, n in list(roles.items())[:40]],
        edges=[
            [a, b, n, "Source link"]
            for (a, b), n in edges.items()
            if a in list(roles)[:40] and b in list(roles)[:40]
        ],
    )


def profile(repo, revision, path, data, title=None, status="Unreviewed"):
    # Type annotations in example code can resemble an agent definition.
    placeholders = {"Str", "Int", "Bool", "String", "None", "True", "False", "List", "Dict"}
    data = {
        **data,
        "roles": [role for role in data["roles"] if role[0] not in placeholders],
        "edges": [edge for edge in data["edges"] if not placeholders.intersection(edge[:2])],
    }
    source = f"https://github.com/{repo}/blob/{revision}/" + quote(path)
    name = title or (
        posixpath.basename(posixpath.dirname(path))
        if posixpath.basename(path).lower() in ("skill.md", "readme.md")
        else posixpath.basename(path)
    )
    return dict(
        repo=repo,
        revision=revision,
        path=path,
        source=source,
        name=name or repo.split("/")[-1],
        kind=kind(path),
        status=status,
        **data,
    )


def guides():
    records = yaml.safe_load(Path(__file__).with_name("guides.yaml").read_text(encoding="utf8"))
    return [profile(**row) for row in records]


def snapshot(db, skills):
    index = {}

    def put(row):
        index[row["repo"].lower(), row["path"], row["revision"]] = row

    count = 0
    for row in skills:
        if row["status"] in ("removed", "stale", "flagged", "invalid", "archived"):
            continue
        if "workflow" in row:
            count += 1
        if row.get("workflow"):
            put(
                profile(
                    row["repo"], row["revision"], row["path"], row["workflow"], row["name"], row["status"]
                )
            )
    files = db.execute(
        "SELECT * FROM workflow_files WHERE version=? ORDER BY repo,path", (VERSION,)
    ).fetchall()
    metadata = {(s["repo"].lower(), s["path"], s["revision"]): s for s in skills}
    for f in files:
        if f["data"]:
            entry = metadata.get((f["repo"].lower(), f["path"], f["revision"]), {})
            if entry.get("status") in ("removed", "stale", "flagged", "invalid", "archived"):
                continue
            put(
                profile(
                    f["repo"],
                    f["revision"],
                    f["path"],
                    json.loads(f["data"]),
                    entry.get("name"),
                    entry.get("status", f["status"]),
                )
            )
    for row in reversed(guides()):
        put(row)
    for r in index.values():
        r["keywords"] = []
        if r.get("summary") or r["signal"] == "Dispatch cue":
            r["keywords"].append("multi-agent")
        if set(r["tags"].get("Task", {})) - {"Software testing", "Code review"}:
            r["keywords"].append("scientific research science")
    result = sorted(
        index.values(),
        key=lambda r: (
            0 if r.get("summary") else 1 if r["signal"] == "Dispatch cue" else 2,
            0 if r["name"] == "Arbor" else 1,
            r["name"].lower(),
        ),
    )
    return result, dict(
        profiles=len(result),
        scanned_skills=count,
        additional_reads=len(files),
        skill_reads=sum(kind(f["path"]) == "Skill" for f in files),
        signal_counts=dict(Counter(r["signal"] for r in result)),
        guides=sum(bool(r.get("summary")) for r in result),
    )


def search(rows, q="", filters=None):
    terms = re.sub("[-_]+", " ", q.lower()).split()

    def match(r):
        for k, value in (filters or {}).items():
            if not value:
                continue
            if k == "Role":
                options = [a[0] for a in r["roles"]]
            elif k in ("kind", "signal"):
                options = [r[k]]
            else:
                options = r["tags"].get(k, {})
            if value not in options:
                return False
        fields = [
            r["name"],
            r["repo"],
            r["path"],
            r.get("summary", ""),
            r["kind"],
            r["signal"],
            *r.get("keywords", []),
            *[v for group in r["tags"].values() for v in group],
            *[a[0] for a in r["roles"]],
        ]
        haystack = re.sub("[-_]", " ", " ".join(fields).lower())
        return all(t in haystack for t in terms)

    return [r for r in rows if match(r)]


def scan(db, args, catalog):
    """Refresh a bounded set of public sources. Keep prior pins when a refresh fails."""
    if not 1 <= args.documents <= 500 or not 1 <= args.repos <= 30:
        raise ValueError("Choose 1–500 documents and 1–30 repositories")
    repos = list(dict.fromkeys(args.repo or []))
    if args.query:
        params = urlencode(dict(q=args.query + " is:public", per_page=args.repos))
        results = catalog.get(f"{catalog.API}/search/repositories?{params}")
        repos.extend(r["full_name"] for r in results["items"] if r.get("private") is False)
    if not repos and not args.indexed:
        raise ValueError("Supply --repo OWNER/REPO, --query or --indexed")
    errors, batches = [], []
    for repo in list(dict.fromkeys(repos))[: args.repos]:
        if not catalog.SLUG.fullmatch(repo):
            raise ValueError("Invalid repository")
        try:
            meta, rev, tree = catalog.inventory(repo, all_files=True)
            if meta["archived"]:
                continue
            batches.append([(meta["repo"], rev, p, "Unreviewed") for p in candidates(tree)])
        except (ValueError, OSError, KeyError) as exc:
            errors.append([repo, str(exc)])
    if args.indexed:
        rows = db.execute("""SELECT s.slug,s.revision,s.path,s.evaluation FROM skills s JOIN repos r USING(slug)
            WHERE s.active AND s.evaluation IS NOT NULL AND r.error IS NULL AND s.error IS NULL
            AND NOT json_extract(r.metadata,'$.archived') ORDER BY s.id""")
        selected = []
        for repo, rev, path, ev in rows:
            ev = json.loads(ev)
            if ev["blocked"] or ev["problems"] or "workflow" in ev:
                continue
            text = ev["name"] + " " + ev["description"]
            selected.append(
                (
                    0 if MENTION.search(text) or DISPATCH.search(text) else 1,
                    repo,
                    rev,
                    path,
                    "Review" if ev["missing"] else "Unreviewed",
                )
            )
        batches.append([r[1:] for r in sorted(selected)])
    seen = {
        (r[0].lower(), r[1], r[2])
        for r in db.execute("SELECT repo,revision,path FROM workflow_files WHERE version=?", (VERSION,))
    }
    jobs = []
    for group in itertools.zip_longest(*batches):
        for item in group:
            if item and (item[0].lower(), *item[1:3]) not in seen and len(jobs) < args.documents:
                seen.add((item[0].lower(), *item[1:3]))
                jobs.append(item)
        if len(jobs) == args.documents:
            break

    def read(item):
        repo, rev, path, status = item
        text = catalog.get(f"{catalog.RAW}/{repo}/{rev}/" + quote(path), True, 524288)
        if scan_text(text, True)[0]:
            return None, "Flagged"
        return detect(text, path), status

    def safe_read(job):
        try:
            return read(job)
        except (ValueError, OSError, KeyError, TypeError, AttributeError, RecursionError) as e:
            return str(e)

    completed = 0
    with ThreadPoolExecutor(6) as pool, db:
        for job, result in zip(jobs, pool.map(safe_read, jobs)):
            if isinstance(result, str):
                errors.append([job[0] + "/" + job[2], result])
                continue
            data, status = result
            completed += 1
            db.execute(
                "INSERT OR REPLACE INTO workflow_files VALUES(?,?,?,?,?,?)",
                (*job[:3], VERSION, json.dumps(data) if data else None, status),
            )
    print(json.dumps(dict(attempted=len(jobs), errors=errors), indent=2))
    if errors and not completed and (jobs or not batches):
        raise RuntimeError("No workflow sources could be refreshed")
