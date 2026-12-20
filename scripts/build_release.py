"""Package every skill in skills/ for download.

Writes dist/<name>.skill for each skill (upload these to Claude) and
dist/all-skills.zip with every skill folder (for Claude Code or Codex).

Usage: python scripts/build_release.py
"""

import argparse
import os
import shutil
import zipfile

from common import SKIP, check_library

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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify licenses and content without writing packages")
    args = parser.parse_args()
    try:
        lock = check_library(ROOT)
    except (OSError, ValueError) as exc:
        parser.error(f"license check failed: {exc}")
    print(f"License check passed for {len(lock)} skills.")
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
            add_folder(everything, folder, name, lock[name].get("source") == "local")
        everything.write(os.path.join(ROOT, "LICENSE"), "LICENSE")
        everything.write(os.path.join(ROOT, "CATALOG.md"), "CATALOG.md")
    print(f"packaged {len(names)} skills into {DIST}")


if __name__ == "__main__":
    main()
