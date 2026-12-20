"""Shared checks used by sync.py and discover.py."""

import hashlib
import os
import re

import yaml

CODE_EXT = {".py", ".sh", ".bash", ".js", ".cjs", ".mjs", ".ts", ".rb", ".pl", ".ps1", ".r", ".R"}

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


def scan_text(text, is_code):
    """Return (blocks, warnings) found in one file's text."""
    blocks, warns = [], []
    for pattern, label in BLOCK_TEXT + (BLOCK_CODE if is_code else []):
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
            ext = os.path.splitext(fname)[1]
            if ext not in CODE_EXT | {".md", ".txt", ".yaml", ".yml", ".json", ".html"}:
                continue
            with open(path, encoding="utf-8", errors="replace") as fh:
                content = fh.read()
            rel = os.path.relpath(path, folder)
            blocks, warns = scan_text(content, ext in CODE_EXT)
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


def folder_hash(folder):
    """Content hash of a folder, to tell whether an upstream skill changed."""
    h = hashlib.sha256()
    for dirpath, dirnames, filenames in sorted(os.walk(folder)):
        dirnames[:] = sorted(d for d in dirnames if d not in {".git", "__pycache__"})
        for fname in sorted(filenames):
            path = os.path.join(dirpath, fname)
            h.update(os.path.relpath(path, folder).encode())
            with open(path, "rb") as fh:
                h.update(fh.read())
    return h.hexdigest()[:16]


def license_name(text):
    """Short name for a license file's text."""
    head = text[:2000].lower()
    checks = [
        ("attribution-noncommercial", "CC BY-NC 4.0"),
        ("creative commons attribution 4.0", "CC BY 4.0"),
        ("apache license", "Apache-2.0"),
        ("mit license", "MIT"),
        ("permission is hereby granted, free of charge", "MIT"),
        ("bsd 3-clause", "BSD-3-Clause"),
        ("bsd 2-clause", "BSD-2-Clause"),
        ("gnu general public license", "GPL"),
        ("mozilla public license", "MPL-2.0"),
    ]
    for needle, label in checks:
        if needle in head:
            return label
    return "see LICENSE"


def first_sentence(text, limit=200):
    text = " ".join(str(text or "").split())
    m = re.search(r"(?<=[.!?])\s", text)
    s = text[: m.start()] if m and m.start() <= limit else text
    return s if len(s) <= limit else s[: limit - 1].rstrip() + "…"
