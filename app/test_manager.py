import base64
import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

APP = Path(__file__).resolve().parent
sys.path.insert(0, str(APP))
from manager import Manager, digest, unpack
from online import inspect_repo
from discover import relevance, value_score


class LocalTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.m = Manager(self.home, APP / "build")
        self.addCleanup(self.m.conn.close)
        self.root = self.m.folder("Codex")

    def test_install_and_undo(self):
        for agent in ("Codex", "Claude Code", "Cursor"):
            result = self.m.change(agent, ["skill-finder", "citation-management"])
            self.assertEqual(len(result["items"]), 2)
            self.assertTrue(all(i["undo"] for i in result["items"]))
            self.assertEqual(
                len(self.m.change(agent, ["skill-finder"], True)["items"]), 1
            )

    def test_foreign_and_edited(self):
        dest = self.root / "peer-review"
        dest.mkdir(parents=True)
        (dest / "SKILL.md").write_text("keep me")
        with self.assertRaises(ValueError):
            self.m.change("Codex", ["literature-review", "peer-review"])
        self.assertFalse((self.root / "literature-review").exists())
        self.assertEqual((dest / "SKILL.md").read_text(), "keep me")
        self.m.change("Codex", ["statistical-analysis"])
        (self.root / "statistical-analysis" / "notes.md").write_text("personal")
        for undo in (True, False):
            with self.assertRaises(ValueError):
                self.m.change("Codex", ["statistical-analysis"], undo)

    def test_update_and_restore(self):
        name = "peer-review"
        self.m.change("Codex", [name])
        self.m.files[name]["extra.txt"] = b"new version"
        self.m.hashes[name] = digest(self.m.files[name])
        self.assertEqual(
            self.m.inventory("Codex")["items"][0]["status"], "Update available"
        )
        self.m.change("Codex", [name])
        self.assertTrue((self.root / name / "extra.txt").exists())
        self.m.change("Codex", [name], True)
        self.assertFalse((self.root / name / "extra.txt").exists())
        self.assertEqual(
            self.m.inventory("Codex")["items"][0]["status"], "Update available"
        )

    def test_transaction_failure(self):
        real = Path.rename

        def fail_once(src, dst):
            if dst.name == "skill-finder":
                raise OSError("test failure")
            return real(src, dst)

        with patch.object(Path, "rename", fail_once), self.assertRaises(OSError):
            self.m.change("Codex", ["peer-review", "skill-finder"])
        self.assertEqual(self.m.inventory("Codex")["items"], [])
        self.assertIsNone(self.m.receipt("Codex", "peer-review"))

    def test_links_paths_and_dependencies(self):
        for n in ["../escape", "live:whatever", "grill-me"]:
            with self.assertRaises(ValueError):
                self.m.change("Codex", [n])
        self.root.mkdir(parents=True, exist_ok=True)
        try:
            (self.root / "peer-review").symlink_to(self.home, target_is_directory=True)
        except OSError:
            self.skipTest("links unavailable")
        with self.assertRaises(ValueError):
            self.m.change("Codex", ["peer-review"])

    def test_reject_archive_escape(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("skill-finder/../extra", "bad")
        with self.assertRaises(ValueError):
            unpack("skill-finder", base64.b64encode(buf.getvalue()))

    def test_evidence_and_topic(self):
        x = dict(
            lists_skill=[], lists_repo=[], stars=0, forks=0, archived=False, age_days=1
        )
        self.assertEqual(value_score(x), value_score(dict(x, evidence={"repo": "a/b"})))
        self.assertEqual(
            value_score(x) + 10,
            value_score(dict(x, evidence={"repo": "a/b", "path": "one"})),
        )
        self.assertEqual(
            relevance(
                "openqodex",
                "A reviewer for code review",
                {"Writing": ["reviewer"], "Code": ["code review"]},
            )[1],
            "Code",
        )

    def test_invalid_repo(self):
        with self.assertRaises(ValueError):
            inspect_repo("owner/repo/other", "")
        with (
            patch("online.get", return_value={"license": {"spdx_id": "None"}}),
            self.assertRaises(ValueError),
        ):
            inspect_repo("owner/repo", "")


if __name__ == "__main__":
    unittest.main()
