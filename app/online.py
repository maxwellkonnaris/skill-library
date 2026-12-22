"""Read-only GitHub discovery. No candidate code is imported or installed."""

import concurrent.futures
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from discover import score_skill
from common import first_sentence

API = "https://api.github.com"
PROJECT = "maxwellkonnaris/skill-library"
SLUG = re.compile(
    r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]{0,99}/[a-zA-Z0-9_-][a-zA-Z0-9_.-]{0,99}"
)


def get(url, raw=False):
    req = urllib.request.Request(url, headers={"User-Agent": "Skill-Finder-local"})
    with urllib.request.urlopen(req, timeout=10) as res:
        limit = 160000 if raw else 6000000
        body = res.read(limit + 1)
        if len(body) > limit:
            raise ValueError("GitHub response too large. Try a smaller repository.")
        return body.decode("utf-8") if raw else json.loads(body)


def inspect_repo(repo, query):
    if not isinstance(repo, str) or not SLUG.fullmatch(repo):
        raise ValueError("Use a public owner/repository name.")
    meta = get(f"{API}/repos/{repo}")
    repo = meta.get("full_name", repo)
    if (meta.get("license") or {}).get("spdx_id") not in ("MIT", "Apache-2.0"):
        raise ValueError(
            "This repository does not report an MIT or Apache-2.0 license."
        )
    tree = get(
        f"{API}/repos/{repo}/git/trees/"
        + urllib.parse.quote(meta["default_branch"], safe="")
        + "?recursive=1"
    )
    sha = tree["sha"]
    paths = [f["path"] for f in tree["tree"] if f["type"] == "blob"]
    skills = [p for p in paths if p == "SKILL.md" or p.endswith("/SKILL.md")]
    keywords = list(dict.fromkeys(re.findall(r"[a-z0-9]{3,}", str(query).lower())))[:12]
    skills.sort(key=lambda p: -sum(k in p.lower() for k in keywords))

    def read(path):
        folder = path.rpartition("/")[0]
        url = f"https://raw.githubusercontent.com/{repo}/{sha}/" + urllib.parse.quote(
            path
        )
        text = get(url, raw=True)
        files = [p for p in paths if not folder or p.startswith(folder + "/")]
        row = score_skill(
            meta, False, text, files, folder, {"Live discovery": keywords}, []
        )
        if row["problems"] or not re.fullmatch("[a-z0-9][a-z0-9-]{0,63}", row["name"]):
            return None
        name = row["name"]
        return dict(
            id="live:" + repo + "/" + folder,
            name=name,
            cat="Live discovery",
            candidate=True,
            title=name.replace("-", " ").capitalize(),
            desc=first_sentence(row["description"], 300),
            prompt=f"Help me decide if {name} fits my task. Explain its requirements first.",
            tags=" ".join(row["matched"]),
            repo=repo,
            license=row["license"],
            flags=row["flags"],
            stars=row["stars"],
            fit=row["fit"],
            lines=row["lines"],
            pushed=row["pushed"],
            link=f"https://github.com/{repo}/tree/{sha}/" + urllib.parse.quote(folder),
        )

    rows, failed = [], 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for result in [pool.submit(read, p) for p in skills[:20]]:
            try:
                item = result.result()
                if item:
                    rows.append(item)
            except (OSError, ValueError, KeyError, TypeError, RecursionError):
                failed += 1
    return dict(
        rows=rows,
        total=len(skills),
        checked=min(20, len(skills)),
        failed=failed,
        truncated=bool(tree.get("truncated")),
    )


def refresh():
    base = f"{API}/repos/{PROJECT}"
    head = get(base + "/commits/main")["sha"]
    if not re.fullmatch("[a-f0-9]{40}", head):
        raise ValueError("Unexpected revision.")
    lock = get(f"https://raw.githubusercontent.com/{PROJECT}/{head}/skills.lock.json")
    release = get(base + "/releases/latest")
    return dict(
        head=head,
        commits={name: v.get("commit", "") for name, v in lock.items()},
        release=release["tag_name"],
        date=release["published_at"][:10],
    )


def repositories(query):
    text = str(query).strip()
    if not 2 <= len(text) <= 80:
        raise ValueError("Type a topic between 2 and 80 characters.")
    q = urllib.parse.urlencode(
        {
            "q": text + " skills fork:false archived:false",
            "sort": "stars",
            "per_page": 12,
        }
    )
    data = get(API + "/search/repositories?" + q)
    return [
        r["full_name"]
        for r in data["items"]
        if SLUG.fullmatch(r["full_name"])
        and (r.get("license") or {}).get("spdx_id") in ("MIT", "Apache-2.0")
    ]


def latest_picks():
    issues = get(
        f"{API}/repos/{PROJECT}/issues?labels=skill-candidates&state=all&per_page=10"
    )
    issue = next(
        (
            i
            for i in issues
            if i.get("user", {}).get("login") == "github-actions[bot]"
            and "pull_request" not in i
            and i["title"].startswith("Skill candidates")
        ),
        None,
    )
    if not issue:
        raise ValueError("No discovery issue from the project workflow was found.")
    rows = []
    cat = "Live discovery"
    for line in issue["body"].splitlines():
        if line.startswith("### "):
            cat = line[4:90]
        match = re.match(
            r"^- \*\*\[`([a-z0-9-]{1,64})`\]\((https://github\.com/[^ )]+)\)\*\* \(([^)]+)\) — value \d+, fit (\d+)\. (.+)$",
            line,
        )
        if not match:
            continue
        name, link, repo, fit, desc = match.groups()
        if not SLUG.fullmatch(repo) or not (
            link == f"https://github.com/{repo}"
            or link.startswith(f"https://github.com/{repo}/tree/")
        ):
            continue
        rows.append(
            dict(
                id="issue:" + repo + "/" + name,
                name=name,
                title=name.replace("-", " ").capitalize(),
                desc=desc[:400],
                cat="Code review" if name == "openqodex" else cat,
                repo=repo,
                link=link,
                license="Check upstream",
                flags=["Discovery issue only. Inspect the current files."],
                candidate=True,
                fit=int(fit),
                tags=name,
                prompt=f"Check whether {name} fits this task.",
            )
        )
    if not rows:
        raise ValueError(
            "No compatible suggestions found. Existing results were retained."
        )
    return dict(rows=rows[:60], number=issue["number"], date=issue["created_at"][:10])
