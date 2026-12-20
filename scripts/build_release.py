"""Package every skill in skills/ for download.

Writes dist/<name>.skill for each skill (upload these to Claude) and
dist/all-skills.zip with every skill folder (for Claude Code or Codex).

Usage: python scripts/build_release.py
"""

import os
import shutil
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SKILLS = os.path.join(ROOT, "skills")
DIST = os.path.join(ROOT, "dist")
SKIP = {".git", "__pycache__", "node_modules", ".DS_Store"}


def add_folder(zf, folder, arc_root):
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP)
        for fname in sorted(filenames):
            if fname in SKIP:
                continue
            path = os.path.join(dirpath, fname)
            zf.write(path, os.path.join(arc_root, os.path.relpath(path, folder)))


def main():
    shutil.rmtree(DIST, ignore_errors=True)
    os.makedirs(DIST)
    names = sorted(n for n in os.listdir(SKILLS) if os.path.isfile(os.path.join(SKILLS, n, "SKILL.md")))
    with zipfile.ZipFile(os.path.join(DIST, "all-skills.zip"), "w", zipfile.ZIP_DEFLATED) as everything:
        for name in names:
            folder = os.path.join(SKILLS, name)
            with zipfile.ZipFile(os.path.join(DIST, f"{name}.skill"), "w", zipfile.ZIP_DEFLATED) as zf:
                add_folder(zf, folder, name)
            add_folder(everything, folder, name)
        everything.write(os.path.join(ROOT, "CATALOG.md"), "CATALOG.md")
    print(f"packaged {len(names)} skills into {DIST}")


if __name__ == "__main__":
    main()
