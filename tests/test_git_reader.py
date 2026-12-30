import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from test_catalog import CFG, META, TEXT, blob, c

git = c.git_reader


class GitReaderTests(unittest.TestCase):
    def setUp(self):
        self.db = c.database(":memory:")
        self.addCleanup(self.db.close)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.repo = self.root / "public.git"
        subprocess.run(["git", "init", "--bare", "-q", "--template=", self.repo], check=True)
        self.source("config", "uploadpack.allowFilter", "true")
        self.source("config", "uploadpack.allowAnySHA1InWant", "true")
        self.fetches = []
        run = git.Repository.run

        def local(reader, *args, **kwargs):
            if args[0] == "fetch":
                self.fetches.append(args)
                self.assertIn("https://github.com/one/demo.git", args)
                args = tuple(self.repo.as_uri() if x.startswith("https://") else x for x in args)
            reader.env["GIT_ALLOW_PROTOCOL"] = "file"
            return run(reader, *args, **kwargs)

        self.enterContext(patch.object(git.Repository, "run", local))
        self.http = self.enterContext(patch.object(c, "get", return_value=TEXT))

    def source(self, *args, data=b""):
        return subprocess.check_output(["git", *args], cwd=self.repo, input=data).decode().strip()

    def queue(self, n=10, slug="one/demo", bad=False, missing=False, large=False):
        docs, commands = [], [b"commit refs/heads/main\ncommitter Test <test@example.org> 1 +0000\ndata 1\nx\n"]
        for i in range(n):
            path = f"{i}/SKILL.md" if i != 9 else "i18n/fr/0/SKILL.md"
            text = TEXT if i % 2 == 0 or missing else TEXT + "More\n"
            if large and i == 1:
                text = "a" * (git.FILE_LIMIT + 1)
            oid = self.source("hash-object", "-w", "--stdin", data=text.encode())
            commands.append(f"M 100644 {oid} {path}\n".encode())
            if bad and i == 1:
                oid = blob(TEXT)
            docs.append((path, oid, [("SKILL.md", oid)]))
        self.source("fast-import", "--quiet", "--force", data=b"".join(commands) + b"\n")
        rev = "a" * 40 if missing else self.source("rev-parse", "refs/heads/main")
        self.db.execute("INSERT INTO repos(slug,origins) VALUES(?, '[]')", (slug,))
        c.record(self.db, slug, dict(META, repo=slug), rev, docs, c.now())

    def crawl(self, limit=None):
        args = SimpleNamespace(repo=None, repos=0, documents=limit, resume=True, skills_only=True)
        return c.crawl(self.db, args, CFG)[1]

    def test_two_fetches_round_robin_and_translation_last(self):
        self.queue(55)
        self.queue(1, "two/tiny")
        result = self.crawl()
        self.assertEqual(result["files_read"], {"git": 55, "http": 1})
        self.assertEqual(len(self.fetches), 2)
        self.assertIn("--stdin", self.fetches[1])
        self.assertEqual(self.http.call_count, 1)
        history = [r[0] for r in self.db.execute("SELECT id FROM history WHERE event='assessed' ORDER BY rowid")]
        self.assertIn("two/tiny/0/SKILL.md", history[:2])
        self.assertIn("i18n/fr", history[-1])
        c.export(self.db, self.root / "out")
        summary = json.loads((self.root / "out/summary.json").read_text())
        self.assertEqual(summary["files_read"], result["files_read"])

    def test_threshold_precedes_run_limit(self):
        self.queue()
        self.assertEqual(self.crawl(1)["files_read"], {"git": 1, "http": 0})
        self.assertEqual(len(self.fetches), 2)

    def test_shared_deadline_preserves_completed_git_reads(self):
        self.queue(12)
        budget = c.ReadBudget(CFG["catalog"])
        check = c.checks
        def expire(*args):
            budget.deadline = 0
            return check(*args)
        with patch.object(c, "ReadBudget", return_value=budget), patch.object(c, "checks", side_effect=expire):
            result = self.crawl()
        self.assertEqual(result["pending"], 11)
        self.assertEqual(result["files_read"], {"git": 1, "http": 0})
        self.assertIn("time limit", result["stop_reason"])
        self.assertEqual(self.crawl()["files_read"], {"git": 11, "http": 0})

    def test_http_fallback_also_verifies_bytes(self):
        self.queue(missing=True)
        self.http.side_effect = [b"changed"] + [TEXT.encode()] * 9
        result = self.crawl()
        self.assertEqual(result["files_read"], {"git": 0, "http": 9})
        self.assertEqual(result["document_errors"], 1)

    def test_missing_revision_falls_back(self):
        self.queue(missing=True)
        result = self.crawl()
        self.assertEqual(result["files_read"], {"git": 0, "http": 10})
        self.assertIn("revision unavailable", result["git_errors"]["one/demo"])

    def test_wrong_recorded_blob_and_changed_bytes(self):
        self.queue(bad=True)
        self.assertEqual(self.crawl()["files_read"]["git"], 9)
        self.assertIn("mismatch", self.db.execute("SELECT error FROM skills WHERE error IS NOT NULL").fetchone()[0])
        with self.assertRaisesRegex(ValueError, "mismatch"):
            git.verify(b"changed", blob(TEXT))
        self.http.assert_not_called()

    def test_oversized_blob_does_not_prevent_other_reads(self):
        self.queue(large=True)
        result = self.crawl()
        self.assertEqual((result["assessed"], result["document_errors"]), (9, 1))
        self.assertEqual(self.db.execute("SELECT error FROM skills WHERE error IS NOT NULL").fetchone()[0], "size limit")
        self.http.assert_not_called()

    def test_http_rate_limit_keeps_git(self):
        self.queue(1, "aaa/tiny")
        self.queue()
        self.http.side_effect = RuntimeError("GitHub rate limit reached")
        result = self.crawl()
        self.assertEqual(result["files_read"], {"git": 10, "http": 0})
        self.assertEqual(result["pending"], 1)
        self.assertIn("rate limit", result["stop_reason"])

    def test_slow_fetch_keeps_http(self):
        self.queue()
        self.queue(1, "two/tiny")
        popen = subprocess.Popen
        def slow(cmd, **kwargs):
            if "fetch" in cmd:
                cmd = [sys.executable, "-c", "import time; time.sleep(20)"]
            return popen(cmd, **kwargs)
        start = time.monotonic()
        with patch.object(git, "MAX_SECONDS", .3), patch.object(subprocess, "Popen", slow):
            result = self.crawl()
        self.assertLess(time.monotonic() - start, 5)
        self.assertIn("time limit", result["git_errors"]["one/demo"])
        self.assertEqual((result["pending"], result["files_read"]["http"]), (10, 1))

    def test_repo_size_limit_keeps_http(self):
        self.queue()
        self.queue(1, "two/tiny")
        with patch.object(git, "MAX_BYTES", 100):
            result = self.crawl()
        self.assertIn("size limit", result["git_errors"]["one/demo"])
        self.assertEqual(result["files_read"], {"git": 0, "http": 1})
        self.assertEqual(result["pending"], 10)

    def test_environment_and_url_restrictions(self):
        with patch.dict(os.environ, GITHUB_TOKEN="secret", GH_TOKEN="secret", GIT_CONFIG_COUNT="99"):
            env = git.Repository(self.root, 1).env
        self.assertFalse({"GITHUB_TOKEN", "GH_TOKEN", "GIT_CONFIG_COUNT"} & env.keys())
        self.assertEqual(env["GIT_ALLOW_PROTOCOL"], "https")
        self.assertEqual(env["GIT_TERMINAL_PROMPT"], "0")
        self.assertEqual(env["GIT_NO_LAZY_FETCH"], "1")
        for slug in ("file:///tmp/repo", "github.com@evil.com/x", "a/../b", "x/y?z"):
            with self.assertRaises(ValueError):
                git.read_repo(slug, "a" * 40, [], 0, None)
