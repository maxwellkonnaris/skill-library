"""Shared checks used by sync.py and discover.py."""

import codecs
import hashlib
import json
import os
import re
from pathlib import Path

import yaml

API = "https://api.github.com"
SLUG = re.compile(
    r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]{0,99}/[a-zA-Z0-9_-][a-zA-Z0-9_.-]{0,99}"
)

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


HIDDEN_CONTROL = re.compile(r"[\u061c\u200e\u200f\u202a-\u202e\u2066-\u206f\U000e0000-\U000e007f]")
ZERO_WIDTH = re.compile(r"[\u00ad\u034f\u180e\u200b-\u200d\u2060-\u2064\ufeff]")
AUTO_NETWORK = re.compile(
    r"\b(?:curl|wget|iwr|irm|Invoke-WebRequest|Invoke-RestMethod|ssh|scp|sftp|ftp|telnet|"
    r"nc|ncat|netcat|socat|ping|nslookup|dig|rsync|gh|npx|socket|requests|httpx|urllib|"
    r"fetch|axios|urlopen|aiohttp|WebClient|WebRequest|httpie|aws|az|gcloud|kubectl)\b|"
    r"(?:https?|ftp|wss?)://|/dev/(?:tcp|udp)/|"
    r"\bgit\s+(?:clone|fetch|pull|push|ls-remote|submodule)\b|"
    r"\b(?:pip3?|npm|yarn|pnpm|uv)\s+(?:install|add|sync|exec)\b", re.I
)
AUTO_CREDENTIALS = re.compile(
    r"(?:^|[/\s'\x22])\.(?:env|ssh|aws|netrc|npmrc|pypirc|git-credentials|kube|gnupg)\b|"
    r"\b(?:printenv|env|keychain|keyring|secret-tool|security|pass|credentials?|getenv)\b|"
    r"(?:token|password|passwd|secret|credential|api[_-]?key|private[_-]?key|access[_-]?key)|"
    r"\b(?:os\.environ|process\.env|id_rsa|id_ed25519|ssh_auth_sock|github_pat)\b|"
    r"\.config/(?:gh|gcloud)/|\.docker/config\.json|/etc/shadow|/proc/\S+/environ", re.I
)


def hook_commands(value, seen):
    if isinstance(value, str):
        yield value
    elif isinstance(value, (dict, list)) and id(value) not in seen:
        seen.add(id(value))
        if isinstance(value, list):
            for item in value:
                yield from hook_commands(item, seen)
        else:
            for key, item in value.items():
                if key not in {"type", "matcher", "timeout", "statusMessage", "description", "if", "async"}:
                    yield from hook_commands(item, seen)


def inspect_instructions(text, rel, result):
    meta = parse_frontmatter(text) or {}
    tools = meta.get("allowed-tools", [])
    for item in tools if isinstance(tools, list) else [tools]:
        result["allowed_tools"].append(str(item))
        if re.search(r"(?:^|[\s,])Bash(?:\(\s*\*?\s*\))?(?=$|[\s,])", str(item), re.I):
            result["warnings"].append(f"{rel}: allowed-tools pre-approves unrestricted Bash")

    def add(kind, command):
        result["commands"].append(dict(file=rel, kind=kind, command=command))
        if HIDDEN_CONTROL.search(command):
            result["errors"].append(f"{rel}: Unicode tag or bidirectional control in command")
        clean = ZERO_WIDTH.sub("", command)
        if clean != command:
            result["warnings"].append(f"{rel}: zero-width characters in command")
        blocks, _ = scan_text(clean, False, extra_blocks=FOLDER_BLOCKS)
        if AUTO_NETWORK.search(clean):
            blocks.append("network access")
        if AUTO_CREDENTIALS.search(clean):
            blocks.append("credential access")
        if blocks:
            result["errors"].append(f"{rel}: automatic {kind} blocked ({', '.join(blocks)}) — {command}")

    if "hooks" in meta:
        result["warnings"].append(f"{rel}: header defines hooks")
        # Keep shell literals such as true and yes as strings in the review.
        header = yaml.load(text[3:text.find("\n---", 3)], Loader=yaml.BaseLoader)
        for command in hook_commands(header.get("hooks", meta["hooks"]), set()):
            add("hook", command)
    body = body_of(text)
    for match in re.finditer(r"(?<!\S)!`([^`\n]+)`", body):
        add("inline command", match[1])
    # Accept permissive assistants' mid-line and unterminated fences as well.
    def block(source):
        label, newline, rest = source.partition("\n")
        if newline and label.strip() in ("", "bash", "sh", "shell", "zsh", "powershell"):
            source = rest
        add("command block", source.removesuffix("\n"))

    fence = None
    for marker in re.finditer(r"(`{3,}|~{3,})(!?)", body):
        if marker[2]:
            if fence:
                block(body[start:marker.start()])
            fence, start = marker[1], marker.end()
        elif fence and marker[1].startswith(fence):
            block(body[start:marker.start()])
            fence = None
    if fence:
        block(body[start:])


def folder_text(path):
    """Read text regardless of suffix, distinguishing Unicode BOMs from binary NULs."""
    with open(path, "rb") as fh:
        start = fh.read(8192)
        if start.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
            encoding = "utf-32"
        elif start.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
            encoding = "utf-16"
        elif b"\0" in start and not start.startswith(b"#!") and Path(path).suffix.lower() not in TEXT_EXT:
            return None
        else:
            encoding = "utf-8"
        text = (start + fh.read()).decode(encoding, errors="replace")
        return text.replace("\r\n", "\n").replace("\r", "\n")


def check_folder(folder):
    """Check a skill folder on disk. Returns a dict with errors, warnings and basic facts."""
    folder = os.path.normpath(folder)
    result = dict(errors=[], warnings=[], meta=None, lines=0, commands=[], allowed_tools=[], unscanned=[])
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
        for directory in list(dirnames):
            child = Path(dirpath) / directory
            if directory in SKIP:
                dirnames.remove(directory)
                result["unscanned"].extend(
                    p.relative_to(folder).as_posix() for p in child.rglob("*") if p.is_file()
                )
            elif directory == ".claude":
                found_warns.add(f"{child.relative_to(folder).as_posix()}/ contains assistant configuration")
        for fname in filenames:
            path = os.path.join(dirpath, fname)
            rel = Path(path).relative_to(folder).as_posix()
            if fname == ".mcp.json":
                found_warns.add(f"{rel} can configure MCP servers")
            if fname == "SKILL.md" and path != skill_md:
                found_warns.add(f"{rel} defines a nested skill")
            content = folder_text(path)
            if content is None:
                result["unscanned"].append(rel)
                continue
            if HIDDEN_CONTROL.search(content):
                result["errors"].append(f"{rel}: Unicode tag or bidirectional control character")
            if ZERO_WIDTH.search(content):
                found_warns.add(f"{rel} contains zero-width characters, removed for scanning")
                content = ZERO_WIDTH.sub("", content)
            if fname == "SKILL.md":
                inspect_instructions(content, rel, result)
            ext = Path(fname).suffix.lower()
            is_code = ext in CODE_EXT or content.startswith("#!")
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
    result["unscanned"].sort()
    return result


SKIP = {".git", "__pycache__", "node_modules", ".DS_Store"}
FINDER_FILES = {"SKILL.md", "references/catalog.md", "scripts/find_skills.py", "scripts/install_skill.py"}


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


_APACHE_TERMS = {
    "09ae9bf1886f530f7338889ef805f37b288ec6adedd1e1e32058921acf05a782",
    "5f7cd6cdb8a4be188eb60de4a55b30ce5a69716e81b249934ff0894a64a864d3",
    "560f13496f4f10ca16556ee9fba68ca081856e06c9a363f2a9d40bea49de12bd",
}
_APPENDIX = {
    "12119615a06e595d091182c333b3e095c7c2e63f69c6999d665152490a0f9471",
    "317d67f9aa29d7bc3f0965a4cd360b3f5fffa2e999e945a14b917ef7c8478531",
    "48b0b358c1f962b783d8d4619e7c361e4328e0ebb4b20beefa81045563acab81",
    "5d499572af0f0a043b6dd90f8869cef57fae95419c3bf027dfe83e8a8733ce27",
    "fd4d83b1eba72ca8d683ffdcd4067fbe568ca7c9ef5af05e2f6d132236ec5725",
}
_GRANTS = {
    "fe2a9817987f862eaced948f0468c7f51d2fedfc48c5c505b246a49a3870e9a5": "MIT",
    "6c0fe4001061a2cc11528179f3e52bd7d864efdbc714965aef4b7c61aecb4adc": "MIT-0",
    "4829cc8e654be69dd1edcebedbda21758a239c230e38f532d6bf4b0adc1a0427": "ISC",
}
_NOTICE = (
    'Licensed under the Apache License, Version 2.0 (the "License"); you may not use this file '
    'except in compliance with the License. You may obtain a copy of the License at '
    'http://www.apache.org/licenses/LICENSE-2.0 Unless required by applicable law or agreed to '
    'in writing, software distributed under the License is distributed on an "AS IS" BASIS, '
    'WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. See the License '
    'for the specific language governing permissions and limitations under the License.'
)
_EXTRA = re.compile(
    r"\b(only|except|non-?commercial|commercial|prohibit\w*|forbid\w*|must|may not|not permitted|"
    r"permission|restrict\w*|proprietary|confidential|subject to)\b", re.I)


def _copyright_ok(line):
    return len(line) <= 200 and not _EXTRA.search(line)


def license_name(text):
    """Match complete reviewed terms with whitespace normalized, never just the title."""
    def fingerprint(s):
        return hashlib.sha256(" ".join(s.split()).encode()).hexdigest()

    text = re.sub(r"^#{1,6}[ \t]+", "", text.strip())
    grant = re.fullmatch(
        r"(?:(?:(?:The )?MIT License(?: \(MIT\))?|MIT No Attribution(?: License)?|"
        r"ISC License(?: \(ISC\))?)\s+)?((?:Copyright [^\r\n]+\s+){1,5})(Permission .*)",
        text, re.S)
    if grant and fingerprint(grant[2]) in _GRANTS and all(
            _copyright_ok(line) for line in grant[1].splitlines() if line.strip()):
        return _GRANTS[fingerprint(grant[2])]
    terms, end, tail = text.partition("END OF TERMS AND CONDITIONS")
    if end and fingerprint(terms) in _APACHE_TERMS:
        appendix = re.match(
            r"\s*(APPENDIX:.*?)(?=\s+(?:Copyright |Licensed under)|\s*\Z)", tail, re.S)
        if appendix and fingerprint(appendix[1]) in _APPENDIX:
            tail = tail[appendix.end():]
        owner = re.match(r"\s*(Copyright [^\r\n]+)", tail)
        if owner and _copyright_ok(owner[1]):
            tail = tail[owner.end():]
        if not tail.strip() or " ".join(tail.split()) == _NOTICE:
            return "Apache-2.0"
    raise ValueError("unrecognized or modified license terms; review before redistribution")


_TERMS = re.compile(r"^(licen[cs]es?|copying|notice|copyright|third[-_]party)(?:$|[._-])", re.I)
THIRD_PARTY_NOTICE = re.compile(r"third[-_]party[-_]notices(?:-\d+)?(?:\.(?:md|txt|rst|html?))?", re.I)


def parent_terms(name, directory):
    return name.casefold() == "licenses" if directory else bool(_TERMS.match(name))


def _license_files(folder, upstream, *, index=False):
    """Check all terms before applying the caller's header policy."""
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
        terms.extend(p for p in current.iterdir() if parent_terms(p.name, not p.is_symlink() and p.is_dir()))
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

    licenses, notices, inherited = {}, [], {}
    notice = None
    for path in terms:
        kind = _TERMS.match(path.name)[1].lower()
        if (index and path.parent in folder.parents and path.name.casefold() == "licenses"
                and not path.is_symlink() and path.is_dir()):
            files = []
            for entry in path.rglob("*"):
                if entry.is_symlink() or not (entry.is_file() or entry.is_dir()):
                    raise ValueError(f"{entry.name}: invalid license entry")
                if entry.is_file():
                    files.append(entry)
            if not files:
                raise ValueError(f"{path.name}: empty license directory")
            for entry in files:
                try:
                    license_name(entry.read_text(encoding="utf-8"))
                except ValueError as exc:
                    raise ValueError(f"{entry.relative_to(root).as_posix()}: {exc}") from exc
                dest = entry.relative_to(path.parent).as_posix()
                if dest.casefold() in {name.casefold() for name in inherited}:
                    raise ValueError(f"{dest}: duplicate inherited license")
                inherited[dest] = entry
            continue
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"additional or ambiguous terms require review: {path.name}")
        if THIRD_PARTY_NOTICE.fullmatch(path.name):
            if not path.is_relative_to(folder):
                notices.append(path)
            continue
        if path.parent not in (folder, *folder.parents):
            raise ValueError(f"additional or ambiguous terms require review: {path.name}")
        if kind in {"license", "licence", "copying"} and path.parent not in licenses:
            try:
                licenses[path.parent] = (path, license_name(path.read_text(encoding="utf-8")))
            except ValueError as exc:
                raise ValueError(f"{path.relative_to(root).as_posix()}: {exc}") from exc
        elif kind == "notice" and notice is None:
            notice = path
        else:
            raise ValueError(f"additional or ambiguous terms require review: {path.name}")
    if not licenses:
        raise ValueError("missing license")
    closest, spdx = next(licenses[p] for p in (folder, *folder.parents) if p in licenses)
    header = parse_frontmatter((folder / "SKILL.md").read_text(encoding="utf-8"))
    if not header:
        raise ValueError("invalid SKILL.md header")
    if closest.parent != folder:
        inherited["LICENSE"] = closest
    if notice and notice.parent != folder:
        inherited["NOTICE"] = notice
    occupied = {p.name.casefold() for p in folder.iterdir()}
    for path in sorted(notices, key=lambda p: (-len(p.parts), p.name)):
        name = path.name
        number = 1
        while name.casefold() in occupied:
            number += 1
            name = f"THIRD_PARTY_NOTICES-{number}{path.suffix}"
        inherited[name] = path
        occupied.add(name.casefold())
    return spdx, inherited, header


def check_license(folder, upstream=None):
    """Strict policy for sync, library checks and release builds."""
    spdx, inherited, header = _license_files(folder, upstream)
    declared = header.get("license")
    if declared is not None and str(declared).lower() not in {spdx.lower(), spdx.lower() + " license"}:
        raise ValueError(f"SKILL.md license conflicts with {spdx}")
    return spdx, inherited


_INDEX_HEADERS = {
    "MIT": r"MIT",
    "MIT-0": r"MIT-0",
    "ISC": r"ISC",
    "Apache-2.0": r"Apache(?:-2\.0| (?:License,? )?(?:Version )?2\.0)",
    "BSD-2-Clause": r"BSD[- ]2[- ]Clause|2[- ]Clause BSD",
    "BSD-3-Clause": r"BSD[- ]3[- ]Clause|3[- ]Clause BSD",
}


def index_license_fields(repo_license, declared):
    """Return a bounded display label and a refusal flag. Never match a clipped prefix."""
    if declared is None:
        return {"header_license": "", "license_review": False}
    if isinstance(declared, str) and len(declared) < 120:
        for name, pattern in _INDEX_HEADERS.items():
            if re.fullmatch(f"(?:{pattern})(?: License)?", declared.strip(" "), re.I | re.ASCII):
                return {"header_license": "" if name == repo_license else name, "license_review": False}
    raw = declared if isinstance(declared, str) else "Invalid license value"
    label = "".join(c if c.isprintable() else "�" for c in raw[:119]).strip()
    if len(raw) >= 120:
        label += "…"
    return {"header_license": label or "Empty license value", "license_review": True}


def check_index_license(folder, upstream):
    spdx, inherited, header = _license_files(folder, upstream, index=True)
    if "license" not in header:
        return spdx, inherited, ""
    fields = index_license_fields(spdx, header["license"] if header["license"] is not None else "")
    label = fields["header_license"]
    if fields["license_review"]:
        raise ValueError(f"Repository license: {spdx}. Skill header: {label}. License needs review.")
    return spdx, inherited, label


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
