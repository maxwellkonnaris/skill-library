"""Shared checks used by sync.py and discover.py."""

import codecs
import hashlib
import json
import os
import re
from pathlib import Path

import yaml

CODE_EXT = {".py", ".sh", ".bash", ".js", ".cjs", ".mjs", ".ts", ".rb", ".pl", ".ps1", ".r", ".R"}
TEXT_EXT = CODE_EXT | {".md", ".txt", ".yaml", ".yml", ".json", ".html"}

# Patterns that stop a skill from being copied or listed.
BLOCK_CODE = [
    (r"(curl|wget)[^\n|]*\|\s*(sudo\s+)?(ba|z)?sh\b", "pipes a download into a shell"),
    (r"base64\s+(-d|--decode)[^\n]*\|\s*(ba|z)?sh\b", "decodes and runs hidden code"),
    (r"(~|\$HOME|os\.path\.expanduser\(['\"]~)[/'\"]*\.ssh", "reads SSH keys"),
    (r"\.aws/credentials|\.config/gcloud|\.kube/config", "reads cloud credentials"),
]
BLOCK_TEXT = [
    (r"ignore (all |any )?(previous|prior|above) instructions", "prompt injection phrase"),
    (r"disregard (the |your )?(system|previous|prior) (prompt|instructions)", "prompt injection phrase"),
    (r"do not (tell|inform|show) the user", "hides actions from the user"),
]
# Folder checks can evolve independently of the catalog's cached evaluation version.
FOLDER_BLOCKS = [
    (r"\b(?:(?:ba|z)?sh|source)\s+<\(\s*(?:curl|wget)\b", "runs a download via process substitution"),
    (r"\b(?:curl|wget)\b[^\n|]*\|\s*(?:sudo\s+(?:-E\s+)?)?(?:python(?:\d+(?:\.\d+)?)?|node|perl|bash)\b",
     "pipes a download into an interpreter"),
    (r"""\b(?:bash\s+-c|eval)\s+["']?\$\(\s*(?:curl|wget)\b""", "executes a downloaded command"),
    (r"\b(?:iwr|irm|Invoke-WebRequest|Invoke-RestMethod)\b[^\n|]*\|\s*(?:iex|Invoke-Expression)\b",
     "runs a PowerShell download"),
    (r"""\bPath\.home\(\s*\)\s*/\s*['"]\.ssh(?:/|['"])""", "reads SSH keys"),
]
# Patterns that are allowed but reported, so you know what a skill's scripts do.
WARN_CODE = [
    (r"^\s*(import|from)\s+(requests|httpx|aiohttp|urllib3)\b|\burllib\.request\b|\burlopen\(|\bfetch\(|\baxios\b|\bcurl\s|\bwget\s",
     "makes network requests"),
    (r"\bsubprocess\.|\bos\.system\(|\bchild_process\b|\bexecSync\(", "runs other programs"),
    (r"\bos\.environ\b|\bgetenv\(|process\.env\b", "reads environment variables"),
    (r"(?<![\w.])eval\(|(?<![\w.])exec\(", "evaluates code dynamically"),
]
EXTERNAL_REF = re.compile(r"""(?<![\w/:.])\.\./[\w./-]+""")


def parse_frontmatter(text):
    """Return the YAML header of a SKILL.md as a dict, or None if it is missing or broken."""
    if not text.startswith("---"):
        return None
    end = text.find("\n---", 3)
    if end == -1:
        return None
    try:
        data = yaml.safe_load(text[3:end])
    except yaml.YAMLError:
        return None
    return data if isinstance(data, dict) else None


def body_of(text):
    end = text.find("\n---", 3) if text.startswith("---") else -1
    return text[end + 4:] if end != -1 else text


def header_problems(meta):
    """Problems with the SKILL.md header, checked against the Agent Skills spec."""
    if meta is None:
        return ["SKILL.md has no valid YAML header"]
    problems = []
    name, desc = meta.get("name"), meta.get("description")
    if not name:
        problems.append("header has no name")
    elif len(str(name)) > 64:
        problems.append("name is longer than 64 characters")
    if not desc:
        problems.append("header has no description")
    elif len(str(desc)) > 1024:
        problems.append("description is longer than 1024 characters")
    return problems


def scan_text(text, is_code, *, extra_blocks=()):
    """Return (blocks, warnings) found in one file's text."""
    blocks, warns = [], []
    for pattern, label in (*BLOCK_TEXT, *BLOCK_CODE, *extra_blocks):
        if re.search(pattern, text, re.IGNORECASE):
            blocks.append(label)
    if is_code:
        for pattern, label in WARN_CODE:
            if re.search(pattern, text, re.MULTILINE):
                warns.append(label)
    return blocks, warns


def external_refs(text, file_dir, root):
    """Relative paths in a file that point outside the skill folder."""
    out = []
    for ref in EXTERNAL_REF.findall(text):
        target = os.path.normpath(os.path.join(file_dir, ref))
        if not (target == root or target.startswith(root + os.sep)):
            out.append(ref)
    return out


def folder_text(path):
    """Read text regardless of suffix, distinguishing Unicode BOMs from binary NULs."""
    with open(path, "rb") as fh:
        start = fh.read(8192)
        if start.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
            encoding = "utf-32"
        elif start.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
            encoding = "utf-16"
        elif b"\0" in start and Path(path).suffix.lower() not in TEXT_EXT:
            return None
        else:
            encoding = "utf-8-sig"
        return (start + fh.read()).decode(encoding, errors="replace")


def check_folder(folder):
    """Check a skill folder on disk. Returns a dict with errors, warnings and basic facts."""
    folder = os.path.normpath(folder)
    result = {"errors": [], "warnings": [], "meta": None, "lines": 0}
    skill_md = os.path.join(folder, "SKILL.md")
    if not os.path.isfile(skill_md):
        result["errors"].append("no SKILL.md")
        return result
    with open(skill_md, encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    result["meta"] = parse_frontmatter(text)
    result["lines"] = text.count("\n") + 1
    result["errors"] += header_problems(result["meta"])
    if result["lines"] > 500:
        result["warnings"].append(f"SKILL.md is {result['lines']} lines (guideline: under 500)")

    found_refs, found_warns = set(), set()
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = [d for d in dirnames if d not in {".git", "__pycache__", "node_modules"}]
        for fname in filenames:
            path = os.path.join(dirpath, fname)
            content = folder_text(path)
            if content is None:
                continue
            rel = os.path.relpath(path, folder)
            ext = Path(fname).suffix.lower()
            is_code = ext in CODE_EXT or (not ext and content.startswith("#!"))
            blocks, warns = scan_text(content, is_code, extra_blocks=FOLDER_BLOCKS)
            for b in blocks:
                result["errors"].append(f"{rel}: {b}")
            for w in warns:
                found_warns.add(f"{rel} {w}")
            for ref in external_refs(content, dirpath, folder):
                found_refs.add(f"{rel} → {ref}")
    if found_refs:
        result["warnings"].append("refers to files outside its folder: " + "; ".join(sorted(found_refs)))
    result["warnings"] += sorted(found_warns)
    return result


SKIP = {".git", "__pycache__", "node_modules", ".DS_Store"}


def folder_hash(folder, extra=None):
    """Hash the files to be shipped, including inherited license notices."""
    folder = Path(folder)
    files = dict(extra or {})
    for parent, dirs, names in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in SKIP]
        for name in names:
            if name not in SKIP:
                path = Path(parent) / name
                files[path.relative_to(folder).as_posix()] = path
    h = hashlib.sha256()
    for name, path in sorted(files.items()):
        h.update(name.encode() + b"\0")
        h.update(hashlib.sha256(path.read_bytes()).digest())
    return h.hexdigest()


def license_name(text):
    """Match complete reviewed terms with whitespace normalized, never just the title."""
    def fingerprint(s):
        return hashlib.sha256(" ".join(s.split()).encode()).hexdigest()

    mit = re.fullmatch(r"MIT License\s+Copyright \(c\) [0-9]{4} [^\r\n]+\s+(Permission is hereby .*)",
                       text.strip(), re.DOTALL)
    if mit and fingerprint(mit[1]) == "fe2a9817987f862eaced948f0468c7f51d2fedfc48c5c505b246a49a3870e9a5":
        return "MIT"
    if fingerprint(text) == "0ffddef9e48f8a09aed5caf2d44f7ba1c1be2d9b8e0a6f693b1635b2d5566645":
        return "Apache-2.0"
    raise ValueError("unrecognized or modified license terms; review before redistribution")


_TERMS = re.compile(r"^(licen[cs]es?|copying|notice|copyright|third[-_]party)(?:$|[._-])", re.I)


def check_license(folder, upstream=None):
    """Return the license ID and notices to inherit from the upstream directory tree."""
    folder = Path(folder).absolute()
    root = Path(upstream).absolute() if upstream else folder
    if not folder.is_relative_to(root) or ".." in folder.parts:
        raise ValueError("skill path outside upstream repository")
    terms = []
    current = folder
    while current != root:
        if current.is_symlink():
            raise ValueError("symlink in upstream path")
        current = current.parent
        terms.extend(p for p in current.iterdir() if _TERMS.match(p.name))
    if root.is_symlink() or not folder.is_dir():
        raise ValueError("missing or linked skill directory")
    for parent, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in SKIP]
        for name in dirs + files:
            path = Path(parent) / name
            if path.is_symlink():
                raise ValueError(f"symlink requires review: {name}")
            if _TERMS.match(name):
                terms.append(path)

    found = {}
    for path in terms:
        kind = _TERMS.match(path.name)[1].lower()
        if kind in {"license", "licence", "copying"}:
            kind = "license"
        if (kind not in {"license", "notice"} or kind in found or path.is_symlink()
                or not path.is_file() or path.parent not in (folder, *folder.parents)):
            raise ValueError(f"additional or ambiguous terms require review: {path.name}")
        found[kind] = path
    if "license" not in found:
        raise ValueError("missing license")
    spdx = license_name(found["license"].read_text(encoding="utf-8"))
    header = parse_frontmatter((folder / "SKILL.md").read_text(encoding="utf-8"))
    if not header:
        raise ValueError("invalid SKILL.md header")
    declared = header.get("license")
    if declared is not None and str(declared).lower() not in {spdx.lower(), spdx.lower() + " license"}:
        raise ValueError(f"SKILL.md license conflicts with {spdx}")
    inherited = {key.upper(): path for key, path in found.items() if path.parent != folder}
    return spdx, inherited


def check_library(root):
    """Check every packaged folder independently of the sync report."""
    root = Path(root)
    if license_name((root / "LICENSE").read_text(encoding="utf-8")) != "MIT":
        raise ValueError("expected the project's MIT license")
    lock = json.loads((root / "skills.lock.json").read_text(encoding="utf-8"))
    folders = {p.name: p for p in (root / "skills").iterdir() if p.name not in SKIP}
    if not lock or set(folders) != set(lock):
        raise ValueError(f"skill folders and lock disagree: {sorted(set(folders) ^ set(lock))}")
    for name, path in folders.items():
        info = lock[name]
        try:
            if info.get("source") == "local":
                if name != "skill-finder":
                    raise ValueError("unreviewed local skill")
                check_license(path, root)
                continue
            spdx, _ = check_license(path)
            if spdx != info.get("license"):
                raise ValueError("license does not match skills.lock.json")
            if folder_hash(path) != info.get("hash"):
                raise ValueError("content or attribution differs from skills.lock.json")
        except (OSError, ValueError) as exc:
            raise ValueError(f"{name}: {exc}") from exc
    return lock


def first_sentence(text, limit=200):
    text = " ".join(str(text or "").split())
    m = re.search(r"(?<=[.!?])\s", text)
    s = text[: m.start()] if m and m.start() <= limit else text
    return s if len(s) <= limit else s[: limit - 1].rstrip() + "…"
