"""Read pinned public blobs in a disposable bare repository."""

import hashlib
import os
import re
import signal
import subprocess
import tempfile
import time
from pathlib import Path


MAX_SECONDS = 180
MAX_BYTES = 200_000_000
FILE_LIMIT = 262144
OID = re.compile("[0-9a-f]{40}")
SLUG = re.compile(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]{0,99}/[a-zA-Z0-9_-][a-zA-Z0-9_.-]{0,99}")


class RevisionUnavailable(OSError):
    """Only a failed revision fetch should switch a large queue to HTTP."""


class RepoLimit(OSError):
    pass


def verify(data, oid):
    if len(data) > FILE_LIMIT:
        raise ValueError("size limit")
    if hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() != oid:
        raise ValueError("blob ID mismatch")
    return data.decode("utf-8-sig")


def _size(root):
    total = 0
    for path in root.rglob("*"):
        try:
            total += path.stat().st_size
        except FileNotFoundError:
            pass  # Git renames temporary packs during a fetch.
    return total


class Repository:
    def __init__(self, root, deadline):
        self.root = root
        self.deadline = min(deadline, time.monotonic() + MAX_SECONDS)
        self.env = dict(
            PATH=os.defpath, HOME=str(root), LC_ALL="C", GIT_CONFIG_NOSYSTEM="1",
            GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0", GIT_ASKPASS="/bin/false",
            GIT_ALLOW_PROTOCOL="https", GIT_NO_LAZY_FETCH="1", GIT_LFS_SKIP_SMUDGE="1",
        )
        if os.name == "nt":
            self.env["SystemRoot"] = os.environ["SystemRoot"]

    def check(self, output=0):
        if time.monotonic() >= self.deadline:
            raise RepoLimit("Git time limit reached")
        if output > MAX_BYTES or _size(self.root) > MAX_BYTES:
            raise RepoLimit("Git repository size limit reached")

    def run(self, *args, data=b""):
        self.check()
        cmd = ["git", "-c", "core.hooksPath=/dev/null", "-c", "credential.helper=",
               "-c", "http.followRedirects=false", "-c", "fetch.recurseSubmodules=false",
               "-c", "fetch.unpackLimit=1", "-c", "gc.auto=0", "-c", "maintenance.auto=false", *args]
        with tempfile.TemporaryFile() as out, subprocess.Popen(
            cmd, env=self.env, cwd=self.root, stdin=subprocess.PIPE, stdout=out,
            stderr=subprocess.DEVNULL, start_new_session=True,
        ) as proc:
            try:
                while True:
                    try:
                        proc.communicate(data, timeout=0.05)
                        break
                    except subprocess.TimeoutExpired:
                        data = None
                        self.check(out.tell())
                self.check(out.tell())
            except BaseException:
                if proc.poll() is None:
                    if os.name == "nt":
                        proc.kill()
                    else:
                        os.killpg(proc.pid, signal.SIGKILL)
                raise
            if proc.returncode:
                raise subprocess.CalledProcessError(proc.returncode, ["git", args[0]])
            out.seek(0)
            return out.read()

    def fetch(self, slug, revision, rows):
        address = f"https://github.com/{slug}.git"
        self.run("init", "--bare", "--quiet", "--template=")
        fetch = ("fetch", "--depth=1", "--no-tags", "--no-recurse-submodules", "--filter=blob:none")
        try:
            self.run(*fetch, address, revision)
        except subprocess.CalledProcessError as exc:
            raise RevisionUnavailable("revision unavailable") from exc
        tree = self.run("ls-tree", "-rz", "--full-tree", revision)
        wanted = {row["path"].encode(): row["blob"] for row in rows}
        valid = set()
        for entry in tree.split(b"\0"):
            if entry:
                meta, path = entry.split(b"\t", 1)
                mode, kind, oid = meta.split()
                if mode in (b"100644", b"100755") and kind == b"blob" and wanted.get(path) == oid.decode():
                    valid.add(path.decode())
        ids = list(dict.fromkeys(r["blob"] for r in rows if r["path"] in valid))
        if not ids:
            return valid, {}
        request = "".join(oid + "\n" for oid in ids).encode()
        self.run(*fetch, "--stdin", address, data=request)
        sizes = self.run("cat-file", "--batch-check", data=request).decode().splitlines()
        small = {}
        for oid, info in zip(ids, sizes, strict=True):
            actual, kind, size = info.split()
            if actual != oid or kind != "blob":
                raise ValueError("unexpected Git object")
            if int(size) <= FILE_LIMIT:
                small[oid] = int(size)
        if sum(small.values()) > MAX_BYTES:
            raise RepoLimit("Git expanded size limit reached")
        return valid, small


def read_repo(slug, revision, rows, deadline, cache):
    """Cache verified bytes by offset, so round-robin evaluation never retains a backlog in RAM."""
    if not SLUG.fullmatch(slug) or not OID.fullmatch(revision):
        raise ValueError("invalid Git source")
    with tempfile.TemporaryDirectory() as tmp:
        repo = Repository(Path(tmp), deadline)
        valid, small = repo.fetch(slug, revision, rows)
        offsets = {}
        cache.seek(0, os.SEEK_END)
        if small:
            data = repo.run("cat-file", "--batch", data="".join(oid + "\n" for oid in small).encode())
            pos = 0
            for oid, size in small.items():
                header = f"{oid} blob {size}\n".encode()
                if not data.startswith(header, pos):
                    raise ValueError("Git blob header mismatch")
                pos += len(header)
                content = data[pos:pos + size]
                pos += size
                if data[pos:pos + 1] != b"\n":
                    raise ValueError("truncated Git blob")
                pos += 1
                try:
                    verify(content, oid)
                except ValueError as exc:
                    offsets[oid] = str(exc)
                else:
                    offsets[oid] = (cache.tell(), size)
                    cache.write(content)
            repo.check()
        return {r["id"]: offsets.get(r["blob"], "size limit") if r["path"] in valid
                else "recorded path or blob ID mismatch" for r in rows}
