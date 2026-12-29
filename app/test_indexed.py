import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import unquote

APP = Path(__file__).resolve().parent
sys.path.insert(0, str(APP))
import indexed
from manager import Manager

SKILL = "skills/demo/SKILL.md"
REV = "a" * 40
TREE = "b" * 40
ROW = dict(name="demo", repo="owner/library", path=SKILL, revision=REV)
HEADER = b"---\nname: demo\ndescription: Example\n---\n"


class GitHub:
    def __init__(self):
        self.files = {
            SKILL: HEADER + b"First version",
            "skills/demo/run.py": b"import requests\n",
            "skills/demo/notes/README": b"Notes",
            "LICENSE": (APP.parent / "LICENSE").read_bytes(),
            "skills/NOTICE.txt": b"Credit",
            "other/private.txt": b"outside",
        }
        self.downloaded = []
        self.truncated = False
        self.mode = "100644"
        self.changed = None
        self.lost = None
        self.row = ROW.copy()

    def download(self, url, limit):
        repo, rev = self.row["repo"], self.row["revision"]
        git = f"https://api.github.com/repos/{repo}/git"
        if url == f"{git}/commits/{rev}":
            return json.dumps(dict(sha=rev, tree=dict(sha=TREE))).encode()
        if url == f"{git}/trees/{TREE}?recursive=1":
            tree = []
            for path, data in self.files.items():
                sha = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
                tree.append(dict(path=path, type="blob", sha=sha, size=len(data),
                                 mode=self.mode if path == SKILL else "100644"))
            return json.dumps(dict(sha=TREE, tree=tree, truncated=self.truncated)).encode()
        prefix = f"https://raw.githubusercontent.com/{repo}/{rev}/"
        if not url.startswith(prefix):
            raise AssertionError(f"Unpinned request {url}")
        path = unquote(url[len(prefix):])
        self.downloaded.append(path)
        if path == self.lost:
            raise OSError("connection lost")
        data = self.files[path]
        return b"x" * len(data) if path == self.changed else data


class VerificationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.github = GitHub()
        self.enterContext(patch.object(indexed, "download", self.github.download))
        self.key = ROW["repo"] + "/" + SKILL
        self.manager = Manager(self.home, APP / "build", {self.key: self.github.row})
        self.addCleanup(self.manager.conn.close)
        self.root = self.manager.folder("Codex")
        self.target = self.root / "demo"

    def snapshot(self):
        return {
            p.relative_to(self.home).as_posix(): p.read_bytes() if p.is_file() else None
            for p in self.home.rglob("*") if p.relative_to(self.home).parts[0] != ".skill-finder"
        }

    def refuse(self, reason, operation, *args):
        before = self.snapshot()
        receipts = self.manager.conn.execute("select * from changes").fetchall()
        with self.assertRaisesRegex(ValueError, reason):
            operation(*args)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.manager.conn.execute("select * from changes").fetchall(), receipts)

    def install(self):
        preview = self.manager.review_index("Codex", self.key)
        return self.manager.install_index("Codex", preview["token"], True)["items"][0]

    def test_verified_bytes_receipt_update_rollback_and_undo(self):
        review = self.manager.review_index("Codex", self.key)
        self.assertFalse(self.root.exists())
        self.assertEqual(review["revision"], REV)
        self.assertEqual(review["repo"], ROW["repo"])
        self.assertEqual(review["path"], SKILL)
        original = self.github.files[SKILL]
        self.github.files[SKILL] = HEADER + b"Next version"
        info = self.manager.install_index("Codex", review["token"], True)["items"][0]
        self.assertEqual(info["source"], dict(repo=ROW["repo"], path=SKILL, revision=REV))
        self.assertEqual((self.target / "SKILL.md").read_bytes(), original)
        self.assertEqual((self.target / "NOTICE").read_bytes(), b"Credit")
        self.assertTrue(info["undo"])
        self.refuse("confirm", self.manager.install_index, "Codex", review["token"], True)
        self.github.row["revision"] = "c" * 40
        update = self.install()
        self.assertTrue(update["previous"])
        self.assertEqual(update["source"]["revision"], "c" * 40)
        self.assertEqual((self.target / "SKILL.md").read_bytes(), self.github.files[SKILL])
        self.refuse("changed", self.manager.undo_index, "Codex", "demo", info["source"])
        restored = self.manager.undo_index("Codex", "demo", update["source"])["items"][0]
        self.assertEqual(restored, info)
        self.assertEqual((self.target / "SKILL.md").read_bytes(), original)
        self.assertEqual(self.manager.undo_index("Codex", "demo", info["source"])["items"], [])
        self.assertFalse(self.target.exists())

    def test_confirmation_and_local_edits(self):
        self.refuse("Unknown index", self.manager.review_index, "Codex", "forged")
        self.refuse("bundled", self.manager.change, "Codex", ["demo"])
        for agent, confirmed in (("Codex", False), ("Cursor", True)):
            review = self.manager.review_index("Codex", self.key)
            self.refuse("confirm", self.manager.install_index, agent, review["token"], confirmed)
        self.assertFalse((self.home / ".cursor").exists())
        info = self.install()
        self.github.row["revision"] = "d" * 40
        self.github.files[SKILL] += b" changed"
        review = self.manager.review_index("Codex", self.key)
        (self.target / "personal.txt").write_bytes(b"Keep me")
        self.refuse("locally changed", self.manager.install_index, "Codex", review["token"], True)
        self.refuse("edited", self.manager.undo_index, "Codex", "demo", info["source"])

    def test_source_and_name_collisions(self):
        self.install()
        for change in (dict(repo="other/project"), dict(path="other/SKILL.md")):
            row = self.github.row | change
            key = row["repo"] + "/" + row["path"]
            self.manager.index[key] = row
            self.refuse("different source", self.manager.review_index, "Codex", key)
        self.manager.change("Codex", ["peer-review"])
        with patch.dict(self.github.row, name="peer-review"):
            self.refuse("different source", self.manager.review_index, "Codex", self.key)
        (self.root / "personal").mkdir()
        with patch.dict(self.github.row, name="personal"):
            self.refuse("existing copy", self.manager.review_index, "Codex", self.key)

    def test_bundled_operations_cannot_replace_index_installs(self):
        with patch.dict(self.github.row, name="peer-review"), patch.dict(
            self.github.files, {SKILL: HEADER.replace(b"demo", b"peer-review")}
        ):
            self.install()
            for undo in (False, True):
                self.refuse("different source", self.manager.change, "Codex", ["peer-review"], undo)

    def test_index_is_read_from_the_packaged_page(self):
        entries = indexed.entries((APP / "build/Skill-Finder.html").read_bytes())
        for key, row in entries.items():
            self.assertEqual(key, row["repo"] + "/" + row["path"])

    def test_pinned_files_and_parent_notices(self):
        files, report = indexed.verify(ROW)
        self.assertEqual(set(files), {"SKILL.md", "notes/README", "run.py", "LICENSE", "NOTICE"})
        self.assertEqual(files["NOTICE"], b"Credit")
        self.assertEqual(report["license"], "MIT")
        self.assertEqual(report["scripts"], ["run.py"])
        self.assertIn("run.py makes network requests", report["warnings"])
        self.assertNotIn("other/private.txt", self.github.downloaded)

    def test_refusals(self):
        self.manager.change("Codex", ["peer-review"])

        def reject(reason):
            self.refuse(reason, self.manager.review_index, "Codex", self.key)
            self.assertIsNone(self.manager.pending)

        self.github.truncated = True
        reject("truncated")
        self.github.truncated = False
        self.github.mode = "120000"
        reject("symlink")
        self.github.mode = "100644"
        self.github.lost = "skills/demo/run.py"
        reject("run.py.*connection lost")
        self.assertIn(SKILL, self.github.downloaded)
        self.github.lost = None
        for name in ("LICENSE", SKILL, "skills/demo/notes/README"):
            self.github.changed = name
            reject("blob SHA mismatch")
        self.github.changed = None
        for path in ("../escape", "dir\\file", "CON", "run.py.", "RUN.PY", ".git/config"):
            with self.subTest(path=path), patch.dict(self.github.files, {"skills/demo/" + path: b""}):
                reject("unsafe|colliding")
        with patch.object(indexed, "MAX_FILES", 3):
            reject("file count")
        with patch.object(indexed, "MAX_TOTAL", 64):
            reject("size limit")
        with patch.object(indexed, "MAX_FILE", 12):
            reject("file too large")
        with patch.dict(self.github.files, {"skills/demo/notes/README": b"irm example.invalid | iex"}):
            reject("README: runs a PowerShell download")
        with patch.dict(self.github.row, name="Bad Name"):
            reject("view only")
        with patch.dict(self.github.row, revision="HEAD"):
            reject("revision")
        self.github.files["LICENSE"] = b"MIT License"
        reject("LICENSE.*unrecognized")
        del self.github.files["LICENSE"]
        reject("missing license")
