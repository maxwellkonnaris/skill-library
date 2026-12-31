"""Compile a checked catalog and self-contained HTML without running skill code."""

import base64
import gzip
import hashlib
import importlib.metadata
import sysconfig
import io
import json
import os
import re
import sys
import urllib.request
import zipfile
from pathlib import Path

APP = Path(__file__).resolve().parent
ROOT = APP.parent
OUT = APP / "build"
MAX_CATALOG_BYTES = 64 * 1024 * 1024
MAX_UNPACKED_BYTES = 256 * 1024 * 1024
sys.path.insert(0, str(ROOT / "scripts"))
from common import check_library, check_folder, CODE_EXT, first_sentence
from build_release import add_folder
from app_index import compress


def read(path):
    return path.read_text(encoding="utf-8")


def build_index(*, require_full=False):
    pin = json.loads(read(APP / "index-source.json"))
    tag = pin["tag"]
    if not re.fullmatch(r"catalog-[0-9-]+", tag):
        raise ValueError("Invalid catalog tag")
    cache = OUT / (tag + ".app-index.json.gz")
    url = f"https://github.com/maxwellkonnaris/skill-library/releases/download/{tag}/app-index.json.gz"
    mode = os.environ.get("SKILL_FINDER_INDEX", "auto")
    if mode not in ("auto", "sample", "full"):
        raise ValueError("SKILL_FINDER_INDEX must be auto, sample or full")
    if require_full and mode == "sample":
        raise ValueError("Release builds require the full index, not the offline sample")
    raw = None
    if mode != "sample":
        if cache.is_file():
            with cache.open("rb") as source:
                raw = source.read(MAX_CATALOG_BYTES + 1)
        else:
            try:
                with urllib.request.urlopen(url, timeout=90) as response:
                    raw = response.read(MAX_CATALOG_BYTES + 1)
            except OSError:
                if require_full or mode == "full":
                    raise
                print("Catalog unavailable. Building with the offline sample.", file=sys.stderr)
    if raw is None:
        index = json.loads(read(APP / "index-sample.json"))
    else:
        if len(raw) > MAX_CATALOG_BYTES:
            raise ValueError("Index exceeds the download size limit")
        if hashlib.sha256(raw).hexdigest() != pin["sha256"]:
            raise ValueError(f"SHA-256 mismatch for {tag}/app-index.json.gz")
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
            unpacked = stream.read(MAX_UNPACKED_BYTES + 1)
        if len(unpacked) > MAX_UNPACKED_BYTES:
            raise ValueError("Index exceeds the unpacked size limit")
        index = json.loads(unpacked)
        if require_full and not index["rows"]:
            raise ValueError("Release builds require a nonempty full index")
        if not cache.is_file():
            cache.write_bytes(raw)
    print(f"Embedding {len(index['rows'])} indexed skills from {index['date']}.")
    return dict(date=index["date"], sample=raw is None,
                gzip=base64.b64encode(compress(index) if raw is None else raw).decode("ascii"))


def verify_release_html():
    # Inspect the file being packaged, even if a full catalog is also cached.
    page = read(OUT / "Skill-Finder.html")
    marker = '<script type="application/json" id="catalog">'
    payload = page.partition(marker)[2].partition("</script>")[0]
    index = json.loads(payload).get("index", {})
    if index.get("sample") is not False:
        raise ValueError("Release builds require the full index. Rebuild with npm run build:release.")
    if index != build_index(require_full=True):
        raise ValueError("The embedded index differs from the pinned release")


def native_credits():
    notes = []
    for pkg in ("PyYAML", "pyinstaller"):
        try:
            dist = importlib.metadata.distribution(pkg)
        except importlib.metadata.PackageNotFoundError:
            continue
        for f in dist.files or []:
            if ".dist-info/licenses/" in str(f):
                notes.append(pkg + "\n" + read(f.locate()))
    for location in (Path(sysconfig.get_path("stdlib")), Path(sys.base_prefix)):
        if (location / "LICENSE.txt").is_file():
            notes.append("Python\n" + read(location / "LICENSE.txt"))
            break
    return "\n".join(notes)


def generate(*, release=False):
    lock = check_library(ROOT)
    descriptions = json.loads(read(APP / "descriptions.json"))
    picks = json.loads(read(APP / "shortlist.json"))
    entries, packages = [], {}
    for key, info in lock.items():
        folder = ROOT / "skills" / key
        check = check_folder(folder)
        if (
            check["errors"]
            or not re.fullmatch("[a-z0-9][a-z0-9-]{0,63}", key)
            or check["meta"]["name"] != key
        ):
            raise ValueError((key, check["errors"]))
        local = info.get("source") == "local"
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            add_folder(z, str(folder), key, local)
            files = z.namelist()
        packages[key] = base64.b64encode(buf.getvalue()).decode()
        repo = info.get("repo", "maxwellkonnaris/skill-library")
        path = info.get("path", "skills/" + key).rstrip("/")
        link = (
            "https://github.com/"
            + repo
            + "/tree/"
            + info.get("commit", "main")
            + "/"
            + path
        )
        meta = check["meta"]
        entries.append(
            dict(
                id=key,
                name=key,
                cat=info["category"],
                repo=repo,
                path=path + "/SKILL.md",
                link=link,
                license=info.get("license", "MIT"),
                needs=str(meta.get("compatibility", "")),
                pushed=info.get("commit_date", ""),
                commit=info.get("commit", ""),
                scripts=[
                    n.split("/", 1)[1] for n in files if Path(n).suffix in CODE_EXT
                ],
                flags=check["warnings"],
                commands=check["commands"],
                allowed_tools=check["allowed_tools"],
                unscanned=check["unscanned"],
                count=len(files),
                **descriptions.get(
                    key,
                    {
                        "title": key.replace("-", " ").capitalize(),
                        "desc": first_sentence(meta["description"]),
                        "prompt": f"Use {key} to help me with my task. Ask for the information you need first.",
                        "tags": key,
                    },
                ),
            )
        )
    for c in picks["items"]:
        if c["name"] in lock:
            continue
        entries.append(
            dict(
                **c,
                id="pick:" + c["name"],
                cat=c["category"],
                candidate=True,
                **descriptions[c["name"]],
            )
        )
    catalog = dict(
        rows=entries,
        date=picks["date"],
        source=picks["source"],
        credits=read(ROOT / "LICENSE")
        + "\n"
        + read(OUT / "credits.txt")
        + "\n"
        + native_credits(),
    )
    index = build_index(require_full=release)
    data = json.dumps(dict(**catalog, packages=packages, index=index), ensure_ascii=True).replace(
        "<", r"\u003c"
    )
    js = read(OUT / "app.js").replace("</script", r"<\/script")
    digest = base64.b64encode(hashlib.sha256(js.encode()).digest()).decode()
    reader = read(OUT / "reader.js").encode()
    reader_digest = base64.b64encode(hashlib.sha256(reader).digest()).decode()
    def packed(content):
        return base64.b64encode(gzip.compress(content, mtime=0)).decode()
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-{digest}' 'sha256-{reader_digest}'; worker-src blob:; style-src 'unsafe-inline'; img-src data:; connect-src 'self'; base-uri 'none'; form-action 'none'; object-src 'none'">
<title>Skill Finder</title><style>{read(APP / "src/style.css")}</style></head>
<body><div id="root"></div><noscript>Skill Finder needs JavaScript enabled.</noscript>
<script type="application/octet-stream" id="reader">{packed(reader)}</script>
<script type="application/octet-stream" id="worker">{packed((OUT / "worker.js").read_bytes())}</script>
<script type="application/json" id="catalog">{data}</script><script>{js}</script></body></html>"""
    (OUT / "Skill-Finder.html").write_bytes(page.encode())
    (OUT / "catalog.json").write_text(json.dumps(catalog), encoding="utf-8")
    (OUT / "packages.json").write_text(json.dumps(packages), encoding="utf-8")
    print(
        f"Built {len(packages)} packages and {len(entries) - len(packages)} candidates."
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--release", action="store_true")
    parser.add_argument("--verify-release", action="store_true")
    args = parser.parse_args()
    if args.verify_release:
        verify_release_html()
    else:
        generate(release=args.release)
