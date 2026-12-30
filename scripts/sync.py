"""Copy every skill listed in sources.yaml from its upstream repo into skills/.

Also writes skills.lock.json, CATALOG.md, the skill-finder's catalog copy, and
reports/sync-report.md (used as the pull request description).

Usage: python scripts/sync.py
"""

import datetime
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

sys.path.insert(0, os.path.dirname(__file__))
from common import SKIP, check_folder, check_library, check_license, first_sentence, folder_hash  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SKILLS = os.path.join(ROOT, "skills")
CACHE = os.path.join(ROOT, ".cache", "repos")
LOCK = os.path.join(ROOT, "skills.lock.json")
IGNORE = shutil.ignore_patterns(*SKIP)


def git(args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def fetch_repo(repo, ref):
    """Shallow-clone or update one upstream repo. Returns (local path, commit, commit date)."""
    dest = os.path.join(CACHE, repo.replace("/", "__") + ("@" + ref if ref else ""))
    url = f"https://github.com/{repo}.git"
    if os.path.isdir(os.path.join(dest, ".git")):
        target = ref or "HEAD"
        git(["fetch", "--depth", "1", "origin", target], cwd=dest)
        git(["reset", "--hard", "FETCH_HEAD"], cwd=dest)
    else:
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        args = ["clone", "--depth", "1", "--quiet"] + (["--branch", ref] if ref else []) + [url, dest]
        git(args)
    return dest, git(["rev-parse", "HEAD"], cwd=dest), git(["log", "-1", "--format=%cs"], cwd=dest)


def main():
    with open(os.path.join(ROOT, "sources.yaml")) as fh:
        sources = yaml.safe_load(fh)["skills"]
    lock = json.loads(Path(LOCK).read_text(encoding="utf-8")) if os.path.exists(LOCK) else {}
    today = datetime.date.today().isoformat()

    repos = {}
    for s in sources:
        if not s.get("local"):
            repos.setdefault((s["repo"], s.get("ref")), None)
    fetch_errors = {}
    for key in repos:
        try:
            repos[key] = fetch_repo(*key)
        except subprocess.CalledProcessError as exc:
            fetch_errors[key] = (exc.stderr or str(exc)).strip().splitlines()[-1:]

    rows, new_lock = [], {}
    for s in sources:
        name, category = s["name"], s.get("category", "Other")
        dest = os.path.join(SKILLS, name)
        if s.get("local"):
            check = check_folder(dest)
            old = lock.get(name, {})
            entry = old if old.get("source") == "local" else {"source": "local"}
            new_lock[name] = {**entry, "category": category}
            rows.append({"name": name, "status": "local", "check": check, "s": s})
            continue

        repo, ref = s["repo"], s.get("ref")
        if repos.get((repo, ref)) is None:
            rows.append({"name": name, "status": "fetch failed", "check": {"errors": fetch_errors.get((repo, ref), []), "warnings": []}, "s": s})
            if name in lock:
                new_lock[name] = lock[name]
            continue
        repo_dir, commit, commit_date = repos[(repo, ref)]
        src = os.path.join(repo_dir, s["path"])
        if not os.path.isdir(src):
            rows.append({"name": name, "status": "missing upstream", "check": {"errors": [f"{s['path']} not found in {repo}"], "warnings": []}, "s": s})
            if name in lock:
                new_lock[name] = lock[name]
            continue

        old = lock.get(name)
        try:
            lic, inherited = check_license(src, repo_dir)
            if old and old.get("license") != lic:
                raise ValueError("license changed; review the new terms before updating")
            check = check_folder(src)
        except (OSError, ValueError) as exc:
            check = {"errors": [f"License check: {exc}"], "warnings": []}
        if check["errors"]:
            status = "blocked"  # keep the previous copy, if any
            if old:
                new_lock[name] = old
        else:
            digest = folder_hash(src, inherited)
            status = "new" if not old else ("unchanged" if old.get("hash") == digest else "updated")
            if status != "unchanged" or not os.path.isdir(dest):
                if os.path.isdir(dest):
                    shutil.rmtree(dest)
                shutil.copytree(src, dest, ignore=IGNORE)
                for filename, path in inherited.items():
                    shutil.copy(path, os.path.join(dest, filename))
            source = {"repo": repo, "path": s["path"], "ref": ref}
            if status == "unchanged":
                entry = {**old, "category": category}
                if any(old.get(k) != v for k, v in source.items()):
                    entry.update(source, commit=commit, commit_date=commit_date)
            else:
                entry = dict(source, commit=commit, commit_date=commit_date, hash=digest,
                             license=lic, category=category, synced=today)
            new_lock[name] = entry
        rows.append({"name": name, "status": status, "check": check, "s": s, "old": old})

    # Remove skills dropped from sources.yaml.
    listed = {s["name"] for s in sources}
    removed = []
    for name in lock:
        if name not in listed:
            removed.append(name)
            shutil.rmtree(os.path.join(SKILLS, name), ignore_errors=True)

    if new_lock != lock:
        with open(LOCK, "w") as fh:
            json.dump(new_lock, fh, indent=2, sort_keys=True)
            fh.write("\n")
    write_report(rows, removed, today)
    check_library(ROOT)
    refresh_catalog(sources, new_lock)

    changed = [r for r in rows if r["status"] in ("new", "updated")] or removed
    print(f"{len(rows)} skills checked; {len(changed)} changed; "
          f"{sum(r['status'] == 'blocked' for r in rows)} blocked.")


def skill_meta(name):
    from common import parse_frontmatter
    path = os.path.join(SKILLS, name, "SKILL.md")
    if not os.path.exists(path):
        return {}
    return parse_frontmatter(Path(path).read_text(encoding="utf-8", errors="replace")) or {}


def refresh_catalog(sources, lock):
    by_cat = {}
    for s in sources:
        if s["name"] in lock:
            by_cat.setdefault(lock[s["name"]].get("category", "Other"), []).append(s["name"])
    lines = [
        "# Skill catalog",
        "",
        "Every skill in this library, grouped by what it is for. Generated by `scripts/sync.py`; do not edit by hand.",
        "",
    ]
    for cat, names in by_cat.items():
        lines += [f"## {cat}", "", "| Skill | What it does | Source | License | Upstream commit date |", "|---|---|---|---|---|"]
        for name in names:
            info, meta = lock[name], skill_meta(name)
            desc = first_sentence(meta.get("description", ""), 220).replace("|", "\\|")
            if info.get("source") == "local":
                src, lic, date = "this repo", "MIT", "—"
            else:
                src = f"[{info['repo']}](https://github.com/{info['repo']}/tree/{info['commit']}/{info['path']})"
                lic, date = info.get("license", ""), info.get("commit_date", "")
            lines.append(f"| `{name}` | {desc} | {src} | {lic} | {date} |")
        lines.append("")
    content = "\n".join(lines).encode("utf-8")
    paths = [Path(ROOT) / "CATALOG.md"]
    if (Path(SKILLS) / "skill-finder").is_dir():
        paths.append(Path(SKILLS) / "skill-finder/references/catalog.md")
    for path in paths:
        if not path.is_file() or path.read_bytes() != content:
            write_catalog(path, content)


def write_catalog(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def write_report(rows, removed, today):
    order = ["blocked", "fetch failed", "missing upstream", "new", "updated", "unchanged", "local"]
    lines = [f"# Skill sync — {today}", ""]
    counts = {k: sum(r["status"] == k for r in rows) for k in order}
    summary = ", ".join(f"{v} {k}" for k, v in counts.items() if v)
    lines += [f"**Summary:** {summary}" + (f", {len(removed)} removed" if removed else "") + ".", ""]
    if counts["blocked"]:
        lines += ["> **Blocked skills were not updated.** Their upstream copy failed a license, safety or format check; "
                  "the previous version (if any) is kept. Read the reasons below before adding them back.", ""]
    lines += ["Review each changed skill's diff in this pull request before merging. "
              "Pay most attention to new or changed scripts.", ""]
    lines += ["| Skill | Status | Upstream | Notes |", "|---|---|---|---|"]
    for r in sorted(rows, key=lambda r: (order.index(r["status"]), r["name"])):
        s, c = r["s"], r["check"]
        if s.get("local"):
            up = "this repo"
        else:
            lockinfo = r.get("old") or {}
            up = f"[{s['repo']}](https://github.com/{s['repo']}/tree/HEAD/{s['path']})"
            if r["status"] == "updated" and lockinfo.get("commit"):
                up += f" ([compare](https://github.com/{s['repo']}/compare/{lockinfo['commit'][:12]}...HEAD))"
        notes = "; ".join(c.get("errors", []) + c.get("warnings", [])) or "—"
        if os.getenv("GITHUB_ACTIONS") == "true" and r["status"] in ("blocked", "fetch failed", "missing upstream"):
            message = f"{r['name']} ({r['status']}): {notes}"
            # Keep all upstream content inside one Actions annotation, including literal escape sequences.
            print("::warning::" + message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A"))
        lines.append(f"| `{r['name']}` | {r['status']} | {up} | {notes.replace('|', '/')} |")
    for name in removed:
        lines.append(f"| `{name}` | removed | — | no longer in sources.yaml |")
    os.makedirs(os.path.join(ROOT, "reports"), exist_ok=True)
    with open(os.path.join(ROOT, "reports", "sync-report.md"), "w") as fh:
        fh.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
