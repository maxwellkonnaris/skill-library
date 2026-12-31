"""Verify the selected public index entry without importing or running its contents."""

import base64
import gzip
import hashlib
import json
import re
import sys
import tempfile
import unicodedata
import urllib.request
from pathlib import Path, PurePosixPath
from urllib.parse import quote

from manager import NAME

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from common import API, SLUG, CODE_EXT, SKIP, THIRD_PARTY_NOTICE, _TERMS, check_folder, check_index_license, parent_terms

MAX_FILES = 100
MAX_FILE = 2_000_000
MAX_TOTAL = 8_000_000
SHA = re.compile("[0-9a-f]{40}")
RESERVED = re.compile(r"(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)", re.I)


def catalog_payload(page):
    marker = b'<script type="application/json" id="catalog">'
    return json.loads(page.partition(marker)[2].partition(b"</script>")[0])


def entries(page):
    index = catalog_payload(page)["index"]
    if index["sample"]:
        return {}
    rows = json.loads(gzip.decompress(base64.b64decode(index["gzip"])))["rows"]
    return {r["repo"] + "/" + r["path"]: r for r in rows}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def download(url, limit):
    request = urllib.request.Request(url, headers={"User-Agent": "Skill-Finder-local"})
    with urllib.request.build_opener(NoRedirect).open(request, timeout=15) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError("response exceeds the size limit")
    return data


def safe_path(path):
    for part in path.split("/"):
        if (part in ("", ".", "..") or part.endswith((" ", ".")) or
                part.lower() in {s.lower() for s in SKIP} or RESERVED.match(part) or
                re.search(r'[\\:*?"<>|\x00-\x1f\x7f]', part) or
                any(unicodedata.category(c) == "Cf" for c in part)):
            raise ValueError(f"{path}: unsafe path")


def select_files(tree, skill):
    if tree.get("truncated") is not False or not isinstance(tree.get("tree"), list):
        raise ValueError(f"{skill}: truncated or incomplete Git tree")
    folder = PurePosixPath(skill).parent
    prefix = "" if folder == PurePosixPath(".") else str(folder) + "/"
    parents = set(folder.parents)
    license_dirs = set()
    files, seen, total = {}, set(), 0
    for item in tree["tree"]:
        path = item["path"]
        posix = PurePosixPath(path)
        ancestor = posix == folder or posix in parents
        terms = posix.parent in parents and parent_terms(posix.name, item["type"] == "tree")
        inherited = any(p.parent in parents and p.name.casefold() == "licenses" for p in posix.parents)
        if not (path.startswith(prefix) or ancestor or terms or inherited):
            continue
        safe_path(path)
        key = unicodedata.normalize("NFC", path).casefold()
        if key in seen:
            raise ValueError(f"{path}: duplicate or case-colliding path")
        seen.add(key)
        if terms and item["type"] == "tree":
            license_dirs.add(posix)
        if item["type"] == "tree" and item["mode"] == "040000":
            continue
        if ancestor or item["type"] != "blob" or item["mode"] not in ("100644", "100755"):
            raise ValueError(f"{path}: symlink, submodule or unsupported entry")
        size = item.get("size")
        if type(size) is not int or not 0 <= size <= MAX_FILE or not SHA.fullmatch(item.get("sha", "")):
            raise ValueError(f"{path}: invalid blob metadata or file too large")
        total += size
        if len(files) >= MAX_FILES or total > MAX_TOTAL:
            raise ValueError(f"{path}: folder exceeds file count or size limit")
        files[path] = item
    for directory in license_dirs:
        if not any(directory in PurePosixPath(p).parents for p in files):
            raise ValueError(f"{directory}: empty license directory")
    if skill not in files:
        raise ValueError(f"{skill}: missing from the pinned tree")
    return files


def verify(row):
    repo, revision, skill = row["repo"], row["revision"], row["path"]
    if not NAME.fullmatch(row["name"]) or RESERVED.match(row["name"]):
        raise ValueError(f"{skill}: unsupported skill name, view only")
    if not SLUG.fullmatch(repo) or not SHA.fullmatch(revision):
        raise ValueError(f"{skill}: invalid repository or revision")
    safe_path(skill)
    if PurePosixPath(skill).name != "SKILL.md":
        raise ValueError(f"{skill}: expected SKILL.md")
    git = f"{API}/repos/{repo}/git"
    try:
        commit = json.loads(download(f"{git}/commits/{revision}", 1_000_000))
        tree_id = commit["tree"]["sha"]
        if commit["sha"] != revision or not SHA.fullmatch(tree_id):
            raise ValueError("unexpected Git commit")
        tree = json.loads(download(f"{git}/trees/{tree_id}?recursive=1", 16_000_000))
        if tree["sha"] != tree_id:
            raise ValueError("unexpected Git tree")
        selected = select_files(tree, skill)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"{skill}: cannot verify pinned tree: {exc}") from exc

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        folder = (root / skill).parent
        files, scripts = {}, []
        for path, item in selected.items():
            try:
                data = download(f"https://raw.githubusercontent.com/{repo}/{revision}/{quote(path)}", item["size"])
                blob = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
                if len(data) != item["size"] or blob != item["sha"]:
                    raise ValueError("Git blob SHA mismatch")
                target = root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("xb") as dest:
                    dest.write(data)
            except (OSError, ValueError) as exc:
                raise ValueError(f"{path}: {exc}") from exc
            if target.is_relative_to(folder):
                rel = target.relative_to(folder).as_posix()
                files[rel] = data
                if target.suffix.lower() in CODE_EXT or item["mode"] == "100755" or data.startswith(b"#!"):
                    scripts.append(rel)
        try:
            license_id, inherited, header_license = check_index_license(folder, root)
        except (ValueError, OSError) as exc:
            terms = [p for p in selected if _TERMS.match(PurePosixPath(p).name)]
            raise ValueError(f"{skill} ({', '.join(terms) or 'LICENSE'}): {exc}") from exc
        for name, source in inherited.items():
            files[name] = source.read_bytes()
            if selected[source.relative_to(root).as_posix()]["mode"] == "100755" or files[name].startswith(b"#!"):
                scripts.append(name)
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            with (folder / name).open("xb") as dest:
                dest.write(files[name])
        result = check_folder(folder)
        if result["errors"]:
            raise ValueError("; ".join(result["errors"]))
        if result["meta"]["name"] != row["name"]:
            raise ValueError(f"{skill}: name does not match the index")
        notices = {p: files[p].decode("utf-8-sig", errors="replace") for p in sorted(files)
                   if THIRD_PARTY_NOTICE.fullmatch(PurePosixPath(p).name)}
        return files, dict(name=row["name"], repo=repo, path=skill, revision=revision,
                           license=license_id, header_license=header_license, notices=notices,
                           files=sorted(files), scripts=sorted(scripts),
                           warnings=result["warnings"], commands=result["commands"],
                           allowed_tools=result["allowed_tools"], unscanned=result["unscanned"])
