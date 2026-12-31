"""Check, install, undo or package one skill from the Skill Finder index.

  python3 install_skill.py check "owner/repo/path/SKILL.md"
  python3 install_skill.py install "owner/repo/path/SKILL.md" --for claude --confirm CODE
  python3 install_skill.py undo NAME --for claude
  python3 install_skill.py list --for claude
  python3 install_skill.py package "owner/repo/path/SKILL.md" --confirm CODE --output FOLDER

"check" changes nothing and prints the CODE for the exact files it checked. Ask the
user before "install", "undo" or "package". No skill's code is ever run.
"""

import argparse
import hashlib
import http.client
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from urllib.parse import unquote

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE), str(HERE / "lib")]
try:
    if not all((HERE / path).is_file() for path in
               ("find_skills.py", "lib/indexed.py", "lib/common.py", "lib/manager.py", "lib/yaml/__init__.py")):
        raise ImportError
    from find_skills import NOTE, clean, load_index
    import indexed
    from manager import Manager, digest
except ImportError:
    sys.exit("This copy of the skill is incomplete. Get the full skill: "
             "https://github.com/maxwellkonnaris/skill-library/releases/latest/download/skill-finder.zip")

ASSISTANTS = {"claude": "Claude Code", "codex": "Codex", "cursor": "Cursor"}
KEEP = ("PATH", "SYSTEMROOT", "HTTPS_PROXY", "https_proxy", "NO_PROXY", "no_proxy", "SSL_CERT_FILE", "GIT_SSL_CAINFO")
direct = indexed.download


def git_tree(row):
    """Read the pinned file list with Git when GitHub's API is blocked or rate-limited."""
    with tempfile.TemporaryDirectory() as folder:
        env = {k: os.environ[k] for k in KEEP if k in os.environ}
        env.update(HOME=folder, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0",
                   GIT_ALLOW_PROTOCOL="https", GIT_NO_LAZY_FETCH="1")

        def git(*args):
            command = ["git", "-c", "core.hooksPath=" + os.devnull, "-c", "credential.helper=", *args]
            return subprocess.run(command, cwd=folder, env=env, check=True, capture_output=True, timeout=120).stdout

        git("init", "-q", "--bare")
        git("fetch", "-q", "--depth=1", "--no-tags", "--filter=blob:none",
            f"https://github.com/{row['repo']}", row["revision"])
        tree_id = git("rev-parse", row["revision"] + "^{tree}").decode().strip()
        items = []
        for entry in git("ls-tree", "-r", "-t", "-z", row["revision"]).split(b"\0"):
            if entry:
                facts, path = entry.split(b"\t", 1)
                mode, kind, sha = facts.decode().split()
                items.append(dict(path=path.decode("utf-8"), mode=mode, type=kind, sha=sha, size=0))
    return tree_id, dict(sha=tree_id, truncated=False, tree=items)


def use_git(row):
    """Answer the checker's API requests from Git. It still verifies every file's fingerprint."""
    tree_id, tree = git_tree(row)
    base = f"https://raw.githubusercontent.com/{row['repo']}/{row['revision']}/"
    files = {}
    for path, item in indexed.select_files(tree, row["path"]).items():
        files[path] = direct(base + indexed.quote(path), indexed.MAX_FILE)
        item["size"] = len(files[path])

    def answer(url, limit):
        if "/git/commits/" in url:
            return json.dumps(dict(sha=row["revision"], tree=dict(sha=tree_id))).encode()
        if "/git/trees/" in url:
            return json.dumps(tree).encode()
        return files[unquote(url[len(base):])]

    indexed.download = answer


def prepare(row):
    """Choose the API or Git before any file is checked."""
    if not indexed.SLUG.fullmatch(row["repo"]) or not indexed.SHA.fullmatch(row["revision"]):
        raise ValueError("Invalid repository or revision.")
    indexed.safe_path(row["path"])
    try:
        direct(f"{indexed.API}/repos/{row['repo']}/git/commits/{row['revision']}", 1_000_000)
    except OSError:
        try:
            use_git(row)
        except (OSError, subprocess.SubprocessError, http.client.HTTPException) as error:
            raise ValueError("GitHub cannot be reached from here. Give the user the link instead.") from error


def describe(files, report):
    result = {
        "note": NOTE,
        "name": report["name"],
        "link": f"https://github.com/{report['repo']}/tree/{report['revision']}/{Path(report['path']).parent.as_posix()}",
        "license": report["license"],
        "files": len(files),
        "scripts": report["scripts"],
        "automatic_commands": report["commands"],
        "allowed_tools": [clean(t, 100) for t in report["allowed_tools"]],
        "warnings": [clean(w, 200) for w in report["warnings"]][:20],
        "not_scanned": report["unscanned"][:20],
        "third_party_notices": sorted(report["notices"]),
        "confirm": digest(files)[:16],
        "reminder": "Passing these checks does not prove the skill is safe.",
    }
    if report["header_license"]:
        result["license_in_skill"] = clean(report["header_license"], 60)
        result["needs_accept_license"] = True
    if report["commands"]:
        result["needs_accept_commands"] = True
    return result


def package(row, args):
    files, report = indexed.verify(row)
    if digest(files)[:16] != args.confirm:
        raise ValueError("The code does not match these files. Run check again and ask the user again.")
    if report["header_license"] and not args.accept_license:
        raise ValueError("The two licenses differ. Ask the user about that, then add --accept-license.")
    if report["commands"] and not args.accept_commands:
        raise ValueError("This skill runs commands automatically. Ask the user about that, then add --accept-commands.")
    target = Path(args.output) / (report["name"] + ".skill")
    with target.open("xb") as output, zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(files.items()):
            archive.writestr(f"{report['name']}/{name}", data)
    return {"packaged": str(target), "sha256": hashlib.sha256(target.read_bytes()).hexdigest()}


def install(row, args, manager, agent):
    key = f"{row['repo']}/{row['path']}"
    report = manager.review_index(agent, key)
    if digest(manager.pending[6])[:16] != args.confirm:
        raise ValueError("The code does not match these files. Run check again and ask the user again.")
    manager.install_index(agent, report["token"], True, args.accept_commands, args.accept_license)
    return {"installed": report["name"], "for": agent, "folder": str(manager.folder(agent) / report["name"]),
            "undo": f"python3 scripts/install_skill.py undo {report['name']} --for {args.assistant}"}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("check", "install", "undo", "list", "package"):
        command = commands.add_parser(name)
        if name != "list":
            command.add_argument("skill")
        if name in ("install", "undo", "list"):
            command.add_argument("--for", dest="assistant", choices=ASSISTANTS, required=True)
        if name in ("install", "package"):
            command.add_argument("--confirm", required=True)
            command.add_argument("--accept-license", action="store_true")
            command.add_argument("--accept-commands", action="store_true")
        if name == "package":
            command.add_argument("--output", default=".")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        row = None
        if args.command in ("check", "install", "package"):
            index = {f"{r['repo']}/{r['path']}": r for r in load_index()["rows"]}
            row = index.get(args.skill)
            if row is None:
                raise ValueError("No indexed skill has this id. Copy it exactly from the search results.")
            prepare(row)
        if args.command == "check":
            result = describe(*indexed.verify(row))
        elif args.command == "package":
            result = package(row, args)
        else:
            agent = ASSISTANTS[args.assistant]
            with tempfile.TemporaryDirectory() as empty:
                (Path(empty) / "packages.json").write_text("{}", encoding="utf-8")
                manager = Manager(Path.home(), empty, {args.skill: row} if row else {})
            if args.command == "install":
                result = install(row, args, manager, agent)
            elif args.command == "list":
                items = manager.inventory(agent)
                result = {"for": agent, "folder": items["folder"],
                          "skills": [{k: i[k] for k in ("name", "status", "undo")} for i in items["items"]]}
            else:
                receipt = manager.receipt(agent, args.skill)
                if not receipt or not receipt[4]:
                    raise ValueError("Skill Finder did not install this skill here, so it cannot undo it.")
                manager.undo_index(agent, args.skill, json.loads(receipt[4]))
                result = {"undone": args.skill, "for": agent,
                          "note": "An earlier version was restored." if receipt[2] else "The skill was moved out of the folder."}
    except (OSError, ValueError, KeyError, sqlite3.Error, http.client.HTTPException) as error:
        sys.exit(f"Nothing was changed. {clean(error, 400)}")
    print(json.dumps(result, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
