"""Bounded public metadata search. Links and evaluation cues are leads only."""

import html
import json
import os
import re
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from urllib.parse import quote, urlencode

import workflows

PROVIDERS = {
    "arxiv": "https://export.arxiv.org/api/query",
    "openalex": "https://api.openalex.org/works",
    "crossref": "https://api.crossref.org/works",
    "europepmc": "https://www.ebi.ac.uk/europepmc/webservices/rest/search",
}
DEFAULT_TOPIC = "scientific discovery"
ARXIV = re.compile(r"\d{4}\.\d{4,5}(?:v\d+)?", re.I)
MULTI = re.compile(r"\b(?:multi[ -]?agents?|multiple agents|agent teams?|collaborating agents)\b", re.I)
GITHUB = re.compile(
    r"https?://(?:www\.)?github\.com/([\w-]{1,100}/[\w.-]{1,100})(?=[/?#\s,;)\]<>\"']|$)", re.I | re.ASCII
)
CUES = {
    "Single-agent comparison": r"\bsingle[- ]agent\b",
    "Baseline": r"\bbaselines?|compared (?:with|to)|outperform",
    "Cost": r"\bcosts?\b|token budget|runtime|\$\d",
    "Reliability": r"reliab|robust|variance|consisten",
    "Failures": r"\bfail(?:ure|ed|s)|error rate",
    "Replication": r"replicat|reproduc",
    "Evaluation": r"evaluat|benchmark|accuracy|success rate",
}
EDITORIAL = ("decision letter", "author response", "peer review report", 'review for "', "review of:")
NUMBER = re.compile(r"\d(?:\s*%|\.\d)|\$\d")


def initialize(db, guides):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS paper_hits(
            provider TEXT, identifier TEXT, topic TEXT, checked TEXT, data TEXT,
            PRIMARY KEY(provider,identifier,topic));
        CREATE TABLE IF NOT EXISTS reviewed_studies(
            source TEXT, reference TEXT, data TEXT, PRIMARY KEY(source,reference));
    """)
    with db:
        for guide in guides:
            for study in guide.get("studies", []):
                db.execute(
                    """INSERT INTO reviewed_studies VALUES(?,?,?)
                    ON CONFLICT(source,reference) DO UPDATE SET data=excluded.data
                    WHERE data!=excluded.data""",
                    (guide["source"], study["reference"], json.dumps(study)),
                )


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def fetch(address):
    if address.split("?")[0] not in PROVIDERS.values() and not re.fullmatch(
        r"https://arxiv\.org/html/\d{4}\.\d{4,5}(?:v\d+)?", address
    ):
        raise ValueError("Unexpected publication endpoint")
    request = urllib.request.Request(
        address, headers={"User-Agent": "Skill-Finder/1.0 (https://github.com/maxwellkonnaris/skill-library)"}
    )
    with urllib.request.build_opener(NoRedirect).open(request, timeout=18) as res:
        data = res.read(4_000_001)
        if len(data) > 4_000_000:
            raise ValueError("Publication response too large")
        return data.decode("utf-8-sig")


def address(provider, topic, limit):
    q = "multi-agent " + topic
    if provider == "arxiv":
        params = dict(search_query=f'all:"multi-agent" AND all:"{topic}"', max_results=limit)
    elif provider == "openalex":
        params = dict(search=q, per_page=limit)
        if key := os.getenv("OPENALEX_API_KEY"):
            params["api_key"] = key
    elif provider == "crossref":
        params = {"query.bibliographic": q, "rows": limit}
    else:
        params = dict(
            query=f'TITLE_ABS:"multi-agent" AND TITLE_ABS:"{topic}"',
            format="json",
            pageSize=limit,
            resultType="core",
        )
    return PROVIDERS[provider] + "?" + urlencode(params)


def entries(provider, raw):
    if provider == "arxiv":
        if "<!DOCTYPE" in raw.upper():
            raise ValueError("Unexpected XML declaration")
        for item in ET.fromstring(raw).findall("{*}entry"):

            def field(key):
                return item.findtext("{*}" + key) or ""

            code = field("id").split("/")[-1]
            if not ARXIV.fullmatch(code):
                raise ValueError("Unexpected arXiv response")
            yield (
                field("title"),
                field("published")[:4],
                "https://arxiv.org/abs/" + code,
                field("summary") + " " + field("comment"),
                field("doi"),
            )
        return
    data = json.loads(raw)
    if provider == "openalex":
        for row in data["results"]:
            words = sorted(
                (i, word)
                for word, positions in (row.get("abstract_inverted_index") or {}).items()
                for i in positions
            )
            yield (
                row.get("title"),
                row.get("publication_year"),
                row.get("id"),
                " ".join(w for i, w in words),
                row.get("doi"),
            )
    elif provider == "crossref":
        for row in data["message"]["items"]:
            doi = row.get("DOI")
            if doi:
                yield (
                    (row.get("title") or [""])[0],
                    row.get("issued", {}).get("date-parts", [[None]])[0][0],
                    "https://doi.org/" + quote(doi, safe="/"),
                    row.get("abstract", ""),
                    doi,
                )
    else:
        for row in data["resultList"]["result"]:
            url = (
                "https://europepmc.org/article/"
                + quote(row["source"], safe="")
                + "/"
                + quote(row["id"], safe="")
            )
            yield row.get("title"), row.get("pubYear"), url, row.get("abstractText", ""), row.get("doi")


def links(text):
    found = {}
    for match in GITHUB.finditer(html.unescape(text)):
        repo = match[1].rstrip(".")
        owner, name = repo.split("/")
        if (
            not name
            or name.startswith(".")
            or owner.lower() in {"topics", "orgs", "users", "features", "collections", "marketplace"}
        ):
            continue
        repo = repo.removesuffix(".git")
        if repo.lower() in {"arxiv/html_feedback", "brucemiller/latexml"}:
            continue
        found.setdefault(repo.lower(), repo)
    return list(found.values())[:10]


def candidate(title, year, url, abstract, doi, topic):
    title = " ".join(html.unescape(re.sub("<[^>]+>", "", title or "")).split())[:500]
    text = title + " " + html.unescape(re.sub("<[^>]+>", " ", abstract or ""))
    words = re.findall(r"\w+", topic.lower())
    if title.lower().startswith(EDITORIAL) or not all(word in text.lower() for word in words):
        return None
    if (
        not title
        or not MULTI.search(text)
        or not re.fullmatch(
            r"https://(?:openalex\.org/W\d+|arxiv\.org/abs/[\dv.]+|doi\.org/\S+|europepmc\.org/article/\S+)",
            url or "",
        )
    ):
        return None
    architectures = [k for k, pat in workflows.SIGNALS["Architecture"].items() if re.search(pat, text, re.I)]
    if re.search(r"\bdebat(?:e|ing)", text, re.I):
        architectures.append("Debate")
    cues = [k for k, pat in CUES.items() if re.search(pat, text, re.I)]
    snippets = []
    for sentence in re.split(r"(?<=[.!?])\s+", " ".join(text[len(title) :].split())):
        if (number := NUMBER.search(sentence)) and any(re.search(p, sentence, re.I) for p in CUES.values()):
            words = sentence.split()
            start = max(0, len(sentence[: number.start()].split()) - 12)
            snippets.append(
                ("… " if start else "")
                + " ".join(words[start : start + 22])
                + (" …" if len(words) > start + 22 else "")
            )
            break
    return dict(
        title=title,
        year=str(year or "")[:4],
        reference=url,
        doi=re.sub(r"^https?://(?:dx\.)?doi.org/", "", doi or "", flags=re.I).lower(),
        repositories=links(abstract or ""),
        architectures=architectures,
        cues=cues,
        excerpts=snippets,
    )


def error_name(exc):
    return f"HTTP {exc.code}" if isinstance(exc, urllib.error.HTTPError) else type(exc).__name__


def collect(db, topic, checked, providers=None, limit=5, pages=0):
    topic = " ".join(MULTI.sub(" ", topic).split())
    if not re.fullmatch(r"[\w -]{1,120}", topic) or not 1 <= limit <= 50 or not 0 <= pages <= 10:
        raise ValueError("Use a plain topic, 1–50 records per source and 0–10 arXiv pages")
    report = dict(topic=topic, checked=checked, counts={}, errors={}, repositories=[])
    for provider in dict.fromkeys(providers or PROVIDERS):
        try:
            raw = fetch(address(provider, topic, limit))
            records = [p for item in entries(provider, raw) if (p := candidate(*item, topic))][:limit]
            for p in records:
                if provider == "arxiv" and not p["repositories"]:
                    old = db.execute(
                        "SELECT data FROM paper_hits WHERE provider=? AND identifier=? AND topic=?",
                        (provider, p["reference"], topic),
                    ).fetchone()
                    if old and (previous := json.loads(old[0])).get("linksFrom"):
                        p.update(repositories=previous["repositories"], linksFrom=previous["linksFrom"])
                if provider == "arxiv" and pages and not p["repositories"] and "linksFrom" not in p:
                    pages -= 1
                    time.sleep(3.1)
                    page = p["reference"].replace("/abs/", "/html/")
                    try:
                        p["repositories"] = links(fetch(page))
                        p["linksFrom"] = page
                    except (OSError, ValueError) as exc:
                        report["errors"][page] = error_name(exc)
                report["repositories"].extend(p["repositories"])
            with db:
                db.executemany(
                    """INSERT INTO paper_hits VALUES(?,?,?,?,?)
                    ON CONFLICT(provider,identifier,topic) DO UPDATE SET checked=excluded.checked,data=excluded.data""",
                    [(provider, p["reference"], topic, checked, json.dumps(p)) for p in records],
                )
            report["counts"][provider] = len(records)
        except (OSError, KeyError, IndexError, TypeError, AttributeError, ValueError, ET.ParseError) as exc:
            report["errors"][provider] = error_name(exc)
    report["repositories"] = list(dict.fromkeys(report["repositories"]))
    return report


def identity(p):
    match = re.search(
        r"(?:arxiv\.org/abs/|10\.48550/arxiv\.)(\d{4}\.\d{4,5})",
        p["reference"].lower() + " " + p.get("doi", ""),
    )
    return "arxiv:" + match[1] if match else p.get("doi") or p["reference"]


def snapshot(db, profiles):
    by_source = {r["source"]: r for r in profiles}
    result = {}
    for source, ref, raw in db.execute("SELECT * FROM reviewed_studies ORDER BY reference"):
        guide = by_source.get(source)
        if not guide or ref not in {s["reference"] for s in guide.get("studies", [])}:
            continue
        s = json.loads(raw)
        p = dict(
            title=s["title"],
            year=str(s["year"]),
            reference=ref,
            doi=s.get("doi", ""),
            workflow=guide["name"],
            source=source,
            repositories=[s.get("companion", guide["repo"])] if s.get("companion", True) else [],
            architectures=list(guide["tags"]["Architecture"]),
            cues=s["facets"],
            study=s,
            origins=[],
        )
        result[identity(p)] = p
    # A title can group candidate versions, but can never confer a reviewed result.
    aliases = {}
    for provider, url, topic, checked, raw in db.execute(
        "SELECT * FROM paper_hits ORDER BY provider,identifier,topic"
    ):
        p = json.loads(raw)
        title = p["title"].casefold()
        if title.startswith(EDITORIAL):
            continue
        key = identity(p)
        if key not in result:
            key = aliases.get(key, aliases.get(title, key))
        entry = result.setdefault(key, dict(p, origins=[]))
        entry["origins"].append(
            dict(
                provider=provider,
                topic=topic,
                checked=checked,
                url=url,
                doi=p["doi"],
                linksFrom=p.get("linksFrom", url),
            )
        )
        if "study" not in entry:
            aliases[title] = aliases[identity(p)] = key
            if p["doi"]:
                aliases[p["doi"]] = key
            for field in ("repositories", "architectures", "cues"):
                entry[field] = list(dict.fromkeys(entry[field] + p[field]))
            entry["excerpts"] = [s for s in entry["excerpts"] + p["excerpts"] if NUMBER.search(s)][:1]
    return sorted(result.values(), key=lambda p: ("study" not in p, p["title"].lower()))
