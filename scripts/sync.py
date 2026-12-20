"""Copy every skill listed in sources.yaml from its upstream repo into skills/.

Also writes skills.lock.json, CATALOG.md, the skill-finder's catalog copy, and
reports/sync-report.md (used as the pull request description).

Usage: python scripts/sync.py
"""

import datetime
import glob
import json
import os
import shutil
import subprocess
import sys

import yaml

sys.path.insert(0, os.path.dirname(__file__))
from common import check_folder, first_sentence, folder_hash, license_name  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SKILLS = os.path.join(ROOT, "skills")
CACHE = os.path.join(ROOT, ".cache", "repos")
LOCK = os.path.join(ROOT, "skills.lock.json")
IGNORE = shutil.ignore_patterns(".git", "__pycache__", "node_modules", ".DS_Store")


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


def repo_license(repo_dir):
    for pattern in ("LICENSE*", "LICENCE*", "COPYING*"):
        hits = sorted(glob.glob(os.path.join(repo_dir, pattern)))
        if hits:
            return hits[0]
    return None


def folder_license(folder):
    hits = sorted(glob.glob(os.path.join(folder, "LICEN[SC]E*")))
    return hits[0] if hits else None


def main():
    with open(os.path.join(ROOT, "sources.yaml")) as fh:
        sources = yaml.safe_load(fh)["skills"]
    lock = json.load(open(LOCK)) if os.path.exists(LOCK) else {}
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
            fetch_errors[key[0]] = (exc.stderr or str(exc)).strip().splitlines()[-1:]

    rows, new_lock = [], {}
    for s in sources:
        name, category = s["name"], s.get("category", "Other")
        dest = os.path.join(SKILLS, name)
        if s.get("local"):
            check = check_folder(dest)
            new_lock[name] = {"source": "local", "category": category}
            rows.append({"name": name, "status": "local", "check": check, "s": s})
            continue

        repo, ref = s["repo"], s.get("ref")
        if repos.get((repo, ref)) is None:
            rows.append({"name": name, "status": "fetch failed", "check": {"errors": fetch_errors.get(repo, []), "warnings": []}, "s": s})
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

        check = check_folder(src)
        digest = folder_hash(src)
        old = lock.get(name)
        if check["errors"]:
            status = "blocked"  # keep the previous copy, if any
            if old:
                new_lock[name] = old
        else:
            status = "new" if not old else ("unchanged" if old.get("hash") == digest else "updated")
            if status != "unchanged" or not os.path.isdir(dest):
                if os.path.isdir(dest):
                    shutil.rmtree(dest)
                shutil.copytree(src, dest, ignore=IGNORE)
            lic_path = folder_license(dest)
            if not lic_path:
                up = repo_license(repo_dir)
                if up:
                    shutil.copy(up, os.path.join(dest, "LICENSE"))
                    lic_path = os.path.join(dest, "LICENSE")
            lic = license_name(open(lic_path, errors="replace").read()) if lic_path else "none found"
            new_lock[name] = {
                "repo": repo, "path": s["path"], "ref": ref, "commit": commit,
                "commit_date": commit_date, "hash": digest, "license": lic,
                "category": category,
                "synced": today if status != "unchanged" else (old or {}).get("synced", today),
            }
        rows.append({"name": name, "status": status, "check": check, "s": s, "old": old})

    # Remove skills dropped from sources.yaml.
    listed = {s["name"] for s in sources}
    removed = []
    for name in lock:
        if name not in listed:
            removed.append(name)
            shutil.rmtree(os.path.join(SKILLS, name), ignore_errors=True)

    with open(LOCK, "w") as fh:
        json.dump(new_lock, fh, indent=2, sort_keys=True)
        fh.write("\n")
    write_catalog(sources, new_lock)
    write_report(rows, removed, today)

    changed = [r for r in rows if r["status"] in ("new", "updated")] or removed
    print(f"{len(rows)} skills checked; {len(changed)} changed; "
          f"{sum(r['status'] == 'blocked' for r in rows)} blocked.")


def skill_meta(name):
    from common import parse_frontmatter
    path = os.path.join(SKILLS, name, "SKILL.md")
    if not os.path.exists(path):
        return {}
    return parse_frontmatter(open(path, encoding="utf-8", errors="replace").read()) or {}


def write_catalog(sources, lock):
    by_cat = {}
    for s in sources:
        if s["name"] in lock:
            by_cat.setdefault(s.get("category", "Other"), []).append(s["name"])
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
                src, lic, date = "this repo", "—", "—"
            else:
                src = f"[{info['repo']}](https://github.com/{info['repo']}/tree/{info['commit']}/{info['path']})"
                lic, date = info.get("license", ""), info.get("commit_date", "")
            lines.append(f"| `{name}` | {desc} | {src} | {lic} | {date} |")
        lines.append("")
    text = "\n".join(lines)
    with open(os.path.join(ROOT, "CATALOG.md"), "w") as fh:
        fh.write(text)
    finder_ref = os.path.join(SKILLS, "skill-finder", "references")
    if os.path.isdir(os.path.dirname(finder_ref)):
        os.makedirs(finder_ref, exist_ok=True)
        with open(os.path.join(finder_ref, "catalog.md"), "w") as fh:
            fh.write(text)


def write_report(rows, removed, today):
    order = ["blocked", "fetch failed", "missing upstream", "new", "updated", "unchanged", "local"]
    lines = [f"# Skill sync — {today}", ""]
    counts = {k: sum(r["status"] == k for r in rows) for k in order}
    summary = ", ".join(f"{v} {k}" for k, v in counts.items() if v)
    lines += [f"**Summary:** {summary}" + (f", {len(removed)} removed" if removed else "") + ".", ""]
    if counts["blocked"]:
        lines += ["> **Blocked skills were not updated.** Their upstream copy failed a safety or format check; "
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
        lines.append(f"| `{r['name']}` | {r['status']} | {up} | {notes.replace('|', '/')} |")
    for name in removed:
        lines.append(f"| `{name}` | removed | — | no longer in sources.yaml |")
    os.makedirs(os.path.join(ROOT, "reports"), exist_ok=True)
    with open(os.path.join(ROOT, "reports", "sync-report.md"), "w") as fh:
        fh.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
