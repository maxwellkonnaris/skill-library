"""Stage the exact tested release assets and pure-Python backend for npm pack."""

import argparse
import hashlib
import importlib.metadata
import json
import re
import shutil
import tempfile
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from app.assemble import build_index

BACKEND = ("app/desktop.py", "app/manager.py", "app/online.py", "app/indexed.py",
           "scripts/common.py", "scripts/discover.py")


def verify_inputs(html, checksum, source):
    if hashlib.sha256(html).hexdigest() != checksum:
        raise ValueError("Offline HTML checksum mismatch")
    if subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip() != source:
        raise ValueError("Release commit does not match HEAD")
    data = json.loads(html.split(b'id="catalog">', 1)[1].split(b"</script>", 1)[0])
    if len(data["packages"]) != 18:
        raise ValueError("Unexpected skill count")
    if data.get("index") != build_index(require_full=True):
        raise ValueError("Expected the full pinned index")
    return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("html", type=Path, help="Tested Skill-Finder-Offline.html")
    ap.add_argument("destination", type=Path)
    ap.add_argument("--sha256", required=True)
    ap.add_argument("--commit", required=True, help="Full tested release commit")
    args = ap.parse_args()
    html = args.html.read_bytes()
    data = verify_inputs(html, args.sha256, args.commit)
    dist = importlib.metadata.distribution("PyYAML")
    if dist.version != "6.0.5":
        raise ValueError("Build with the PyYAML version in app/requirements.txt")
    out = args.destination.resolve()
    out.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        build = root / "app" / "build"
        build.mkdir(parents=True)
        (build / "Skill-Finder.html").write_bytes(html)
        (build / "packages.json").write_text(
            json.dumps(data["packages"]), encoding="utf-8"
        )
        for name in ("LICENSE", *BACKEND, "distribution/npm/launch.mjs",
                     "distribution/npm/README.md", "distribution/npm/package.json"):
            expected = subprocess.check_output(
                ["git", "show", args.commit + ":" + name], cwd=ROOT
            )
            if expected != (ROOT / name).read_bytes():
                raise ValueError("Source differs from release commit: " + name)
            target = root / (Path(name).name if name.startswith("distribution/npm/") else name)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(expected)
        lib = root / "scripts" / "yaml"
        lib.mkdir()
        for item in dist.files or []:
            if str(item).startswith("yaml/") and item.suffix == ".py":
                shutil.copyfile(item.locate(), lib / item.name)
            elif str(item).endswith(".dist-info/licenses/LICENSE"):
                shutil.copyfile(item.locate(), lib / "LICENSE")
        if not (lib / "LICENSE").is_file() or not (lib / "__init__.py").is_file():
            raise ValueError("The PyYAML package or license is incomplete")
        (root / "launch.mjs").chmod(0o755)
        meta = json.loads((root / "package.json").read_bytes())
        # Published docs switch after release. The archive must link to its own tag.
        readme = root / "README.md"
        version = meta["version"]
        readme.write_text(re.sub(r"(?<=finder-v)\d+\.\d+\.\d+(?:-rc\.\d+)?|(?<=skill-finder-)\d+\.\d+\.\d+(?:-rc\.\d+)?(?=\.tgz)",
                                 version, readme.read_text(encoding="utf-8")), encoding="utf-8")
        meta["skillFinder"] = {"htmlSha256": args.sha256, "source": args.commit}
        (root / "package.json").write_text(json.dumps(meta, indent=2) + "\n")
        subprocess.run(
            [
                "npm.cmd" if shutil.which("npm.cmd") else "npm",
                "pack",
                "--ignore-scripts",
                "--pack-destination",
                str(out),
            ],
            cwd=root,
            check=True,
        )


if __name__ == "__main__":
    main()
