"""Static workflow discovery. Never import, execute or follow links in an upstream file."""

import hashlib
import json
import itertools
import posixpath
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote, urlencode

import yaml
import research
from common import scan_text

VERSION = 5
QUERY = research.QUERY
query_terms = research.query_terms
search = research.search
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
        "Statistical analysis": r"\b(?:statistical (?:analys\w*|methods?|rigor|tests?|models?|inference|implementation|review|logic|assumptions)|(?:regression|data) analys[ie]s|descriptive statistics|pre-registered analysis)\b",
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
    r"\b(?:spawn_agent|delegate_task|dispatch_agent)\s*\("
    r"|(?<![-/\w])(?:spawn(?:s|ing|ed)?|launch(?:es|ing|ed)?|dispatch(?:es|ing|ed)?|"
    r"delegat(?:e|es|ing|ed)|assign(?:s|ing|ed)?|invok(?:e|es|ing|ed))\s+"
    r"(?:(?:[\w-]+ ){0,5}to )?(?:[\w-]+ ){0,6}?"
    r"(?:sub[- ]?agents?|agents?|reviewers?)\b"
    r"(?![-/]| (?:server|engine|skills?|plugins?|folder|definition|framework|sdk|query|context|workflow|tools?)\b)",
    re.I,
)
MENTION = re.compile(
    r"\b(?:multi[- ]?agents?|sub[- ]?agents?|agent teams?|parallel agents?|"
    r"agents in parallel|team of agents|agentic workflow|agent orchestration|"
    r"agent framework|multiple (?:llm )?agents?|agent swarm|crewAI|langgraph)\b",
    re.I,
)
NEGATIVE = re.compile(
    r"\b(?:no|never|avoid|without(?! human intervention\b)|cannot|can't|not|don't|won't|disabled|forbid\w*)\b",
    re.I,
)
ROLE = re.compile(
    r"\b(coordinator|supervisor|orchestrator|statistician|analyst|researcher|"
    r"executor|implementer|reviewer|critic|planner|verifier|moderator|scientist|"
    r"developer|writer|editor|investigator|auditor|worker|coder|validator)s?\b",
    re.I,
)
LABEL = r"[a-zA-Z][\w-]{1,38}"
EDGE = re.compile(
    rf"""\b({LABEL})["']?\s*(?:--?>|→|=>|\bhands? off to\b|\bdelegates? to\b)\s*["']?(?=({LABEL})\b)""", re.I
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
SENDER = re.compile(rf"\b({LABEL})(?: agent)?\s*$", re.I)
TRANSFER = re.compile(
    rf"\b({LABEL})(?: agent)?\s+(?:sends?|passes?|returns?|forwards?|reports?|hands? off)"
    rf"\s+(?:[\w-]+\s+){{0,5}}?to (?:the |a |an )?({LABEL})\b",
    re.I,
)
QUALIFIER = re.compile(
    r"^(?:a|an|the|one|two|three|four|five|six|each|all|n|\d+|new|fresh|independent|"
    r"parallel|concurrent|additional|another|multiple|specialized|separate|native|other|"
    r"affected|appropriate|next|many|final|dedicated|individual|per-task|general-purpose|ai|"
    r"its|only|that|real|single|right|both|named|relevant|strongest-model|background|"
    r"permanent|competing|cheap|local|matching|these|those|any|this)$",
    re.I,
)
TYPED_AGENT = re.compile(rf"""["']?\bsubagent_type["']?\s*[:=]\s*["']({LABEL})["']""", re.I)
AGENT_HEADING = re.compile(r"^(?:#+\s+)?Agent (\d{1,2})\s*[-—:]\s*([\w &/-]{2,60})", re.I)
ROSTER = re.compile(
    r"\b(?:spawn|dispatch|launch) (?:these |the following )?(\d{1,2}) (?:parallel )?(?:sub-?)?agents\b", re.I
)


def dispatch_links(line, current):
    """Caller denotes the unspecified invoking context, never a claimed supervisor role."""
    for match in DISPATCH.finditer(line):
        words = match.group().lower().split()
        if len(words) < 2 or words[0] in {"assigned", "dispatched", "delegated", "launched", "spawned"}:
            continue
        sender = SENDER.search(line[: match.start()])
        source = sender[1].title() if sender and ROLE.fullmatch(sender[1]) else current or "Caller"
        if re.search(r"\bteam lead\s*$", line[: match.start()], re.I):
            source = "Team lead"
        if "to" in words:
            words = words[words.index("to") :]
        modifiers = [s for s in words[1:-1] if not QUALIFIER.fullmatch(s)]
        noun = words[-1].removesuffix("s").replace("-", "")
        if noun == "reviewer":
            modifiers.append(noun)
        if len(modifiers) > 3 or any(
            s
            in {
                "of",
                "on",
                "in",
                "by",
                "and",
                "or",
                "as",
                "for",
                "with",
                "so",
                "via",
                "launch",
                "per",
                "using",
                "across",
                "when",
            }
            for s in modifiers
        ):
            continue
        if modifiers in (["agent", "tool"], ["task"]):
            modifiers = []
        if not modifiers and noun == "agent" and source == "Caller":
            if not words[0].startswith(("spawn", "dispatch", "delegat")) and not words[-1].endswith("s"):
                continue
        target = (" ".join(modifiers) or noun).title()
        if target != source:
            yield source, target
    for a, b in TRANSFER.findall(line):
        if ROLE.fullmatch(a) and ROLE.fullmatch(b) and a.lower() != b.lower():
            yield a.title(), b.title()


def clauses(content):
    """Keep source positions while limiting negation to the instruction it qualifies."""
    forbidden = False
    for number, raw in content:
        line = raw[:1800].replace("*", "").replace("\x60", "").strip()
        if re.fullmatch(r"(?i)#*\s*(?:never|do not|don't|avoid|prohibited|forbidden)\s*:?", line):
            forbidden = True
            continue
        if not line or (forbidden and re.match(r"^(?:[-+•]|\d+[.)])\s", line)):
            continue
        forbidden = False
        if re.match(r"(?i)^(?:from\s+\S+\s+import|import\s+|backstory\s*[:=])", line):
            continue
        for part in re.split(r"(?<=[.!?;])\s+|,\s*(?:but|instead)\s+", line, flags=re.I):
            negative = NEGATIVE.search(part)
            if negative:
                part = part[: negative.start()].rstrip()
            if part:
                yield number, part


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
    named_edges, relation = {}, {}
    content = list(lines(text, path))
    if not content:
        return None
    statements = list(clauses(content))
    roster_line = next_agent = roster_size = 0
    for i, (n, line) in enumerate(statements):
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
        if typed := TYPED_AGENT.search(line):
            if typed[1].lower() != "general-purpose":
                named_edges.setdefault((current or "Caller", typed[1].title()), n)
        if roster := ROSTER.search(line):
            roster_line, next_agent, roster_size = n, 1, min(16, int(roster[1]))
        if heading := AGENT_HEADING.match(line):
            label = heading[2].strip()
            roles.setdefault(label, n)
            if roster_line and n - roster_line <= 200 and int(heading[1]) == next_agent <= roster_size:
                pointers.setdefault(label, {})["dispatch"] = roster_line
                named_edges.setdefault(("Caller", label), n)
                relation[("Caller", label)] = "Dispatch"
                next_agent += 1
            else:
                roster_line = 0
            for num, detail in statements[i + 1 : i + 7]:
                if detail.startswith("#") or AGENT_HEADING.match(detail):
                    break
                field = re.match(
                    r"^-?\s*(Role|Focus|Tools|Inputs?|Outputs?|Task|Reads|Context|Spawn with):", detail, re.I
                )
                if not field:
                    continue
                key = field[1].lower()
                pointers.setdefault(label, {})[key] = num
                if key == "spawn with":
                    named_edges.setdefault(("Caller", label), num)
                    relation[("Caller", label)] = "Dispatch"
                    dispatch = dispatch or num
        if action or TRANSFER.search(line):
            for a, b in dispatch_links(line, current):
                named_edges.setdefault((a, b), n)
                relation.setdefault((a, b), "Dispatch" if action else "Handoff")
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
    if not (dispatch or mention or edges or category in ("Agent definition", "Workflow")):
        named_edges = {key: n for key, n in named_edges.items() if relation.get(key) != "Handoff"}
    if any("spawn with" in fields for fields in pointers.values()):
        for generic in ("Review", "Reviewer"):
            named_edges.pop(("Caller", generic), None)
    if any(b not in ("Agent", "Subagent") and a == "Caller" for a, b in named_edges):
        for generic in ("Agent", "Subagent"):
            named_edges.pop(("Caller", generic), None)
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
    for n, line in statements:
        for group, label, pattern in PATTERNS:
            if label == "Parallel" and "parallel session" in line.lower():
                continue
            if label not in tags.get(group, {}) and pattern.search(line):
                tags.setdefault(group, {})[label] = n
    if edges:
        tags.setdefault("Coordination", {})["Explicit links"] = next(iter(edges.values()))
    if len(tags.get("Architecture", {})) > 1 and "Single agent" not in tags["Architecture"]:
        tags["Architecture"]["Hybrid"] = max(tags["Architecture"].values())
    references = {}
    for n, line in statements:
        for target in re.findall(
            r"(?<![\w:/])((?:\.\.?/)?[\w./-]+\.(?:md|ya?ml|json|toml|py|ipynb))\b", line
        ):
            if len(references) < 50 and not target.startswith("/"):
                references.setdefault(target, n)
    text_index = " ".join(line.lower() for _, line in statements)
    return dict(
        fingerprint=hashlib.sha256(" ".join(text_index.split()).encode()).hexdigest(),
        vocabulary=sorted(set(re.findall(r"[a-z]{3,30}", text_index)))[:4000],
        references=references,
        signal="Dispatch cue" if dispatch else "Link cue" if edges else "Mention" if mention else "Resource",
        pointers={k: v for k, v in pointers.items() if k in list(roles)[:40]},
        line=dispatch or next(iter(edges.values()), None) or mention or single or 1,
        tags=tags,
        roles=[[label, n] for label, n in list(roles.items())[:40]],
        edges=[
            [a, b, n, relation.get((a, b), "Source link")]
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
        if row.get("workflow_version") != VERSION:
            continue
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
        if r.get("summary"):
            r["diagram"] = "Source guide"
        elif any(a != "Caller" for a, b, *_ in r["edges"]):
            r["diagram"] = "Source endpoints"
        elif any(b not in {"Agent", "Subagent"} for a, b, *_ in r["edges"]):
            r["diagram"] = "Named target"
        elif r["edges"]:
            r["diagram"] = "Generic dispatch"
        else:
            r["diagram"] = "No links"
        if (
            r.get("summary")
            or r["signal"] == "Dispatch cue"
            or any(ROLE.fullmatch(a) and ROLE.fullmatch(b) for a, b, *_ in r["edges"])
        ):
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
    research.annotate(db, result)
    return result, dict(
        profiles=len(result),
        scanned_skills=count,
        additional_reads=len(files),
        skill_reads=sum(kind(f["path"]) == "Skill" for f in files),
        signal_counts=dict(Counter(r["signal"] for r in result)),
        diagram_counts=dict(Counter(r["diagram"] for r in result)),
        query=QUERY,
        topics=research.related_topics(result),
        guides=sum(bool(r.get("summary")) for r in result),
    )


def scan(db, args, catalog, *, quiet=False):
    """Refresh a bounded set of public sources. Keep prior pins when a refresh fails."""
    refresh = getattr(args, "refresh", False)
    limit = 4000 if (args.indexed or refresh) and not (args.repo or args.query) else 500
    if not 1 <= args.documents <= limit or not 1 <= args.repos <= 30:
        raise ValueError(f"Choose 1–{limit} documents and 1–30 repositories")
    repos = list(dict.fromkeys(args.repo or []))
    if getattr(args, "sources", None):
        sources = json.loads(args.sources.read_text(encoding="utf8"))
        if not isinstance(sources, list) or not all(
            isinstance(r, str) and catalog.SLUG.fullmatch(r) for r in sources
        ):
            raise ValueError("Expected a JSON list of public owner/repository names")
        repos.extend(sources)
    errors, batches = [], []
    if args.query:
        params = urlencode(dict(q=args.query + " is:public", per_page=args.repos))
        try:
            results = catalog.get(f"{catalog.API}/search/repositories?{params}")
            repos.extend(r["full_name"] for r in results["items"] if r.get("private") is False)
        except (OSError, KeyError, ValueError, RuntimeError) as exc:
            if not repos:
                raise
            errors.append(["repository search", str(exc)])
    if refresh:
        prior = db.execute(
            """SELECT repo,revision,path,status FROM workflow_files WHERE version!=?
            UNION SELECT s.slug,s.revision,s.path,'Unreviewed' FROM skills s JOIN repos r USING(slug)
            WHERE active AND s.error IS NULL AND r.error IS NULL AND json_extract(s.evaluation,'$.workflow_version') != ?
            AND NOT json_extract(r.metadata,'$.archived') ORDER BY 1,3""",
            (VERSION, VERSION),
        )
        batches.append([tuple(row) for row in prior])
    if not repos and not args.indexed and not refresh:
        raise ValueError("Supply --repo OWNER/REPO, --query or --indexed")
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
            if ev["blocked"] or ev["problems"] or ev.get("workflow_version") == VERSION:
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
    report = dict(attempted=len(jobs), completed=completed, errors=errors)
    if not quiet:
        print(json.dumps(report, indent=2))
    if errors and not completed and (jobs or not batches):
        raise RuntimeError(f"No workflow sources could be refreshed: {errors[0][1]}")
    return report
