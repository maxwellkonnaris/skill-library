"""Local skill inventory and transactions for bundled and verified index files."""

import base64
import hashlib
import io
import json
import os
import re
import secrets
import sqlite3
import stat
import tempfile
import threading
import time
import zipfile
from pathlib import Path

TARGETS = {"Codex": ".agents", "Claude Code": ".claude", "Cursor": ".cursor"}
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")


def regular(path):
    return not path.is_symlink() and not path.is_junction()


def digest(files):
    h = hashlib.sha256()
    for name, data in sorted(files.items()):
        h.update(name.encode() + b"\0" + hashlib.sha256(data).digest())
    return h.hexdigest()


def fingerprint(path):
    result = {}
    total = 0

    def raise_error(error):
        raise error

    for parent, dirs, names in os.walk(path, onerror=raise_error):
        for name in dirs + names:
            f = Path(parent) / name
            if not regular(f):
                return None
        for name in names:
            f = Path(parent) / name
            total += f.stat().st_size
            if not f.is_file() or total > 32_000_000 or len(result) >= 2000:
                return None
            result[f.relative_to(path).as_posix()] = f.read_bytes()
    return digest(result)


def unpack(name, payload):
    files = {}
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(payload))) as archive:
        for info in archive.infolist():
            parts = info.filename.split("/")
            if (
                len(parts) < 2
                or parts[0] != name
                or any(
                    p in ("", ".", "..")
                    or ":" in p
                    or "\\" in p
                    or p.endswith((" ", "."))
                    for p in parts
                )
                or stat.S_ISLNK(info.external_attr >> 16)
            ):
                raise ValueError("Unexpected package path")
            files["/".join(parts[1:])] = archive.read(info)
    if "SKILL.md" not in files:
        raise ValueError("Incomplete package")
    return files


class Manager:
    def __init__(self, home, build, index=None):
        self.home = Path(home).resolve()
        self.store = self.home / ".skill-finder"
        if not regular(self.store) or not regular(self.store / "library.sqlite3"):
            raise ValueError("Use a local data folder without links.")
        self.store.mkdir(exist_ok=True, mode=0o700)
        self.conn = sqlite3.connect(
            self.store / "library.sqlite3", check_same_thread=False
        )
        self.lock = threading.RLock()
        self.conn.execute(
            "create table if not exists state (id text primary key, data text)"
        )
        self.conn.execute(
            "create table if not exists changes (agent text, name text, stamp text, backup text, previous text)"
        )
        if "source" not in {r[1] for r in self.conn.execute("pragma table_info(changes)")}:
            self.conn.execute("alter table changes add column source text")
        self.index = index or {}
        self.pending = None
        data = json.loads((Path(build) / "packages.json").read_text(encoding="utf-8"))
        self.files = {k: unpack(k, v) for k, v in data.items() if NAME.fullmatch(k)}
        self.hashes = {k: digest(v) for k, v in self.files.items()}

    def get(self, key):
        row = self.conn.execute("select data from state where id=?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def save(self, key, value):
        with self.conn:
            self.conn.execute(
                "insert or replace into state values (?,?)", (key, json.dumps(value))
            )

    def folder(self, agent):
        if agent not in TARGETS:
            raise ValueError("Choose a supported local assistant.")
        root = self.home / TARGETS[agent] / "skills"
        if not all(
            regular(d)
            for d in (root.parent, root, root.parent / ".skill-finder-history")
        ):
            raise ValueError(
                "Linked assistant folders are read-only. Use ZIP export instead."
            )
        return root

    def receipt(self, agent, name):
        return self.conn.execute(
            "select rowid,stamp,backup,previous,source from changes where agent=? and name=? order by rowid desc limit 1",
            (agent, name),
        ).fetchone()

    def inventory(self, agent):
        root = self.folder(agent)
        items = []
        if root.is_dir():
            for p in sorted(root.iterdir()):
                match = p.name in self.files
                linked = not regular(p)
                rec = self.receipt(agent, p.name)
                if not rec and not match and not linked and not (p / "SKILL.md").is_file():
                    continue
                source = json.loads(rec[4]) if rec and rec[4] else None
                current = None
                if (match or rec) and not linked and p.is_dir():
                    try:
                        current = fingerprint(p)
                    except OSError:
                        pass
                if linked:
                    status = "Linked folder"
                elif rec and current != rec[1]:
                    status = "Locally changed"
                elif source:
                    status = "Installed from index"
                elif rec:
                    status = (
                        "Current"
                        if current == self.hashes.get(p.name)
                        else "Update available"
                    )
                elif match:
                    status = (
                        "Same files"
                        if current == self.hashes[p.name]
                        else "Existing copy"
                    )
                else:
                    status = "External"
                items.append(
                    dict(
                        name=p.name,
                        source=source,
                        status=status,
                        undo=bool(rec and current == rec[1]),
                        previous=bool(rec and rec[2]),
                    )
                )
        return dict(agent=agent, folder=str(root), items=items)

    def _index_target(self, agent, name, source):
        target = self.folder(agent) / name
        rec = self.receipt(agent, name)
        if not regular(target):
            raise ValueError(f"{name}: linked destination")
        if target.exists() or rec:
            prior = json.loads(rec[4]) if rec and rec[4] else None
            if (not prior or prior["repo"].casefold() != source["repo"].casefold()
                    or prior["path"] != source["path"]):
                raise ValueError(f"{name}: existing copy or different source. No files replaced.")
            if not target.is_dir() or fingerprint(target) != rec[1]:
                raise ValueError(f"{name}: missing or locally changed installation")
        return rec

    def review_index(self, agent, key):
        from indexed import verify

        self.pending = None
        row = self.index.get(key)
        if not row or key != row["repo"] + "/" + row["path"]:
            raise ValueError("Unknown index entry.")
        if not NAME.fullmatch(row["name"]):
            raise ValueError(f"{row['path']}: unsupported skill name, view only")
        name = row["name"]
        source = {k: row[k] for k in ("repo", "path", "revision")}
        rec = self._index_target(agent, name, source)
        files, report = verify(row)
        if rec and rec[1] == digest(files):
            raise ValueError(f"{name}: the verified files are already installed.")
        token = secrets.token_urlsafe(32)
        self.pending = (agent, token, time.monotonic() + 300, name, source, rec, files)
        return dict(report, token=token, update=bool(rec))

    def install_index(self, agent, token, confirmed):
        review, self.pending = self.pending, None
        if (confirmed is not True or not review or review[:2] != (agent, token)
                or time.monotonic() >= review[2]):
            raise ValueError("Check the files again and confirm this installation.")
        name, source, rec, files = review[3:]
        if self._index_target(agent, name, source) != rec:
            raise ValueError("Installation changed. Check the files again.")
        return self._apply(agent, [name], False, {name: files}, source)

    def undo_index(self, agent, name, source):
        if not isinstance(name, str) or not NAME.fullmatch(name):
            raise ValueError("Invalid name.")
        rec = self.receipt(agent, name)
        if not rec or not rec[4] or source != json.loads(rec[4]):
            raise ValueError("Index installation changed. Scan again.")
        return self._apply(agent, [name], True, {}, source)

    def change(self, agent, names, undo=False):
        if (
            not isinstance(names, list)
            or not names
            or any(not isinstance(n, str) or n not in self.files for n in names)
        ):
            raise ValueError("Select a bundled release.")
        if len(set(names)) != len(names) or (undo and len(names) != 1):
            raise ValueError("Invalid selection.")
        return self._apply(agent, names, undo, self.files)

    def _apply(self, agent, names, undo, files, source=None):
        root = self.folder(agent)
        existing = {row["name"]: row for row in self.inventory(agent)["items"]}
        for n in names:
            if not source and existing.get(n, {}).get("source"):
                raise ValueError(f"{n}: managed from a different source.")
            if source and n in existing and not existing[n]["source"]:
                raise ValueError(f"{n}: existing copy from another source.")
            if undo:
                if not existing.get(n, {}).get("undo"):
                    raise ValueError("Cannot undo a missing or edited installation.")
            elif not source and n in existing and existing[n]["status"] != "Update available":
                raise ValueError(f"{n} already exists. No existing copy was replaced.")
        if (
            not undo
            and "grill-me" in names
            and "grilling" not in names
            and not (root / "grilling" / "SKILL.md").is_file()
        ):
            raise ValueError("Install grilling first or include it in this selection.")
        if (
            undo
            and names == ["grilling"]
            and "grill-me" in existing
            and not existing["grilling"]["previous"]
        ):
            raise ValueError(
                "The grill-me shortcut still needs grilling. Undo the shortcut first."
            )
        root.mkdir(parents=True, exist_ok=True)
        history = root.parent / ".skill-finder-history"
        history.mkdir(mode=0o700, exist_ok=True)
        moves = []
        try:
            with self.conn:
                for name in names:
                    target = root / name
                    rec = self.receipt(agent, name)
                    stage = Path(tempfile.mkdtemp(dir=history))
                    old = stage / "previous"
                    new = stage / "incoming"
                    if undo:
                        if rec[2]:
                            new = history / rec[2]
                            if (
                                new.resolve().parent.parent != history
                                or not regular(new)
                                or fingerprint(new) != rec[3]
                            ):
                                raise ValueError(
                                    "Saved version has changed. No files replaced."
                                )
                        self.conn.execute(
                            "delete from changes where rowid=?", (rec[0],)
                        )
                    else:
                        for rel, content in files[name].items():
                            f = new / rel
                            f.parent.mkdir(parents=True, exist_ok=True)
                            with f.open("xb") as output:
                                output.write(content)
                        self.conn.execute(
                            "insert into changes (agent,name,stamp,backup,previous,source) values (?,?,?,?,?,?)",
                            (
                                agent,
                                name,
                                digest(files[name]),
                                str(old.relative_to(history))
                                if name in existing
                                else "",
                                rec[1] if rec else "",
                                json.dumps(source) if source else None,
                            ),
                        )
                    if name in existing:
                        if not regular(target) or fingerprint(target) != rec[1]:
                            raise ValueError("Local files changed. Scan again.")
                        target.rename(old)
                        moves.append((old, target))
                    if not undo or rec[2]:
                        if target.exists() or not regular(target):
                            raise ValueError("Destination changed. Scan again.")
                        new.rename(target)
                        moves.append((target, new))
        except Exception:
            for src, dst in reversed(moves):
                if not dst.exists() and regular(dst):
                    src.rename(dst)
            raise
        return self.inventory(agent)
