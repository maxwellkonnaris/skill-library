"""Package every skill in skills/ for download.

Writes dist/<name>.skill for each skill (upload these to Claude) and
dist/all-skills.zip with every skill folder (for Claude Code or Codex).

Usage: python scripts/build_release.py
"""

import argparse
import hashlib
import importlib.metadata
import json
import os
import shutil
import zipfile
from pathlib import Path

from common import FINDER_FILES, SKIP, check_library

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SKILLS = os.path.join(ROOT, "skills")
DIST = os.path.join(ROOT, "dist")


def add_folder(zf, folder, arc_root, local):
    if local:
        zf.write(os.path.join(ROOT, "LICENSE"), f"{arc_root}/LICENSE")
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP)
        for fname in sorted(filenames):
            if fname in SKIP:
                continue
            path = os.path.join(dirpath, fname)
            zf.write(path, os.path.join(arc_root, os.path.relpath(path, folder)))


def finder_files(root):
    folder = root / "skills/skill-finder"
    names = {p.relative_to(folder).as_posix() for p in folder.rglob("*")
             if p.is_file() and not SKIP.intersection(p.relative_to(folder).parts)}
    if names != FINDER_FILES:
        raise ValueError("unexpected or missing file in skill-finder")
    dist = importlib.metadata.distribution("PyYAML")
    if dist.version != "6.0.5":
        raise ValueError("Building skill-finder requires PyYAML==6.0.5")
    files = {
        "ranking.py": root / "scripts/ranking.py",
        "search_terms.json": root / "scripts/search_terms.json",
        "index-source.json": root / "app/index-source.json",
        "lib/common.py": root / "scripts/common.py",
        "lib/indexed.py": root / "app/indexed.py",
        "lib/manager.py": root / "app/manager.py",
    }
    for item in dist.files or []:
        if str(item).startswith("yaml/") and item.suffix == ".py":
            files["lib/" + str(item)] = item.locate()
        elif str(item).endswith(".dist-info/licenses/LICENSE"):
            files["lib/yaml/LICENSE"] = item.locate()
    if "lib/yaml/LICENSE" not in files or "lib/yaml/__init__.py" not in files:
        raise ValueError("The PyYAML package or license is incomplete")
    return {"skill-finder/scripts/" + name: path.read_bytes() for name, path in files.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify licenses and content without writing packages")
    parser.add_argument("--index", type=Path, help="embed the checksum-verified app-index.json.gz in the standalone skill")
    args = parser.parse_args()
    try:
        lock = check_library(ROOT)
    except (OSError, ValueError) as exc:
        parser.error(f"license check failed: {exc}")
    print(f"License check passed for {len(lock)} skills.")
    index = None
    try:
        if args.index:
            pin = json.loads((Path(ROOT) / "app/index-source.json").read_bytes())
            index = args.index.read_bytes()
            if hashlib.sha256(index).hexdigest() != pin["sha256"]:
                raise ValueError("index checksum does not match app/index-source.json")
        shared = finder_files(Path(ROOT)) if "skill-finder" in lock and not args.check else {}
    except (OSError, ValueError, KeyError, importlib.metadata.PackageNotFoundError) as exc:
        parser.error(str(exc))
    if args.check:
        return
    shutil.rmtree(DIST, ignore_errors=True)
    os.makedirs(DIST)
    names = sorted(lock)
    with zipfile.ZipFile(os.path.join(DIST, "all-skills.zip"), "w", zipfile.ZIP_DEFLATED) as everything:
        for name in names:
            folder = os.path.join(SKILLS, name)
            with zipfile.ZipFile(os.path.join(DIST, f"{name}.skill"), "w", zipfile.ZIP_DEFLATED) as zf:
                add_folder(zf, folder, name, lock[name].get("source") == "local")
                if name == "skill-finder":
                    for arcname, data in shared.items():
                        zf.writestr(arcname, data)
                        everything.writestr(arcname, data)
                    if index is not None:
                        zf.writestr("skill-finder/scripts/app-index.json.gz", index, zipfile.ZIP_STORED)
            if name == "skill-finder":
                shutil.copyfile(Path(DIST) / "skill-finder.skill", Path(DIST) / "skill-finder.zip")
            add_folder(everything, folder, name, lock[name].get("source") == "local")
        everything.write(os.path.join(ROOT, "LICENSE"), "LICENSE")
        everything.write(os.path.join(ROOT, "CATALOG.md"), "CATALOG.md")
    print(f"packaged {len(names)} skills into {DIST}")


if __name__ == "__main__":
    main()
