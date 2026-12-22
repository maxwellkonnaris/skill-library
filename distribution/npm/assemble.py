"""Stage the exact tested release assets and pure-Python backend for npm pack."""

import argparse
import hashlib
import importlib.metadata
import json
import shutil
import tempfile
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
HTML_SHA = "bb34839b04be2ac211e49f406d379e20189dffde391d80fa69cdf670cb03ae08"
SOURCE = "22cffe38d39ffdc8b402bc1e506b49e997854238"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("html", type=Path, help="Skill-Finder-Offline.html from RC 1")
    ap.add_argument("destination", type=Path)
    args = ap.parse_args()
    html = args.html.read_bytes()
    if hashlib.sha256(html).hexdigest() != HTML_SHA:
        raise ValueError("Expected the published RC 1 offline edition")
    data = json.loads(html.split(b'id="catalog">', 1)[1].split(b"</script>", 1)[0])
    if len(data["packages"]) != 18:
        raise ValueError("Unexpected skill count")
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
        for name in [
            "LICENSE",
            "app/desktop.py",
            "app/manager.py",
            "app/online.py",
            "scripts/common.py",
            "scripts/discover.py",
        ]:
            expected = subprocess.check_output(
                ["git", "show", SOURCE + ":" + name], cwd=ROOT
            )
            if expected != (ROOT / name).read_bytes():
                raise ValueError("Source changed since RC 1: " + name)
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_bytes(expected)
        lib = root / "scripts" / "yaml"
        lib.mkdir()
        for item in dist.files or []:
            if str(item).startswith("yaml/") and item.suffix == ".py":
                shutil.copyfile(item.locate(), lib / item.name)
            elif str(item).endswith(".dist-info/licenses/LICENSE"):
                shutil.copyfile(item.locate(), lib / "LICENSE")
        if not (lib / "LICENSE").is_file() or not (lib / "__init__.py").is_file():
            raise ValueError("The PyYAML package or license is incomplete")
        for name in ["launch.mjs", "README.md"]:
            shutil.copyfile(HERE / name, root / name)
        (root / "launch.mjs").chmod(0o755)
        meta = json.loads((HERE / "package.json").read_text())
        meta["skillFinder"] = {"htmlSha256": HTML_SHA, "source": SOURCE}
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
