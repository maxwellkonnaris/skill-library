import contextlib
import io
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import bundles as b
import catalog
import research
import workflows as w


class BundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = b.kit()

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name)
        self.project = self.path / "my project"
        self.project.mkdir()
        self.hashes = {k: v["sha256"] for k, v in self.data["items"].items()}
        trust = patch.object(b, "TRUSTED", self.hashes)
        trust.start()
        self.addCleanup(trust.stop)

    def build(self, key):
        m = b.plan(self.data, key)
        target = self.path / (key + ".zip")
        b.pack(self.data, m, target)
        return b.load(target)

    def test_all_presets_are_self_contained(self):
        for key in self.data["atlas"]:
            m, files = self.build(key)
            self.assertFalse(m["tested"])
            for tree in files.values():
                self.assertIn("SKILL.md", tree)
                self.assertTrue(any(n.lower().startswith("license") for n in tree))
            with self.assertRaises(FileExistsError):
                b.pack(self.data, m, self.path / (key + ".zip"))

    def test_switching_preserves_shared_skills_and_other_projects(self):
        stats = self.build("statistical-analysis")
        replication = self.build("replication")

        def change(action, pair, **opts):
            return b.project(action, self.project, "codex", *pair, **opts)

        self.assertTrue(change("on", stats, dry_run=True)["added"])
        self.assertFalse(list(self.project.iterdir()))
        change("on", stats)
        self.assertFalse(change("on", stats)["added"])
        change("on", replication)
        sibling = self.path / "sibling"
        sibling.mkdir()
        b.project("on", sibling, "codex", *stats)
        self.assertEqual(change("off", stats)["disabled"], ["peer-review"])
        status = b.project("status", self.project, "codex")
        self.assertEqual(status["plans"]["replication"], replication[0])
        self.assertTrue((sibling / ".agents/skills/peer-review/SKILL.md").exists())
        self.assertTrue((self.project / ".agents/skills/statistical-analysis/SKILL.md").exists())
        self.assertFalse(change("off", replication)["active"])
        self.assertFalse(list((self.project / ".agents/skills").iterdir()))

    def test_collisions_and_edits_are_never_overwritten(self):
        bundle = self.build("replication")
        root = self.project / ".claude/skills"
        existing = root / "statistical-analysis"
        existing.mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "unmanaged"):
            b.project("on", self.project, "claude", *bundle)
        self.assertEqual(list(root.iterdir()), [existing])
        b.project("on", self.project, "cursor", *bundle)
        edit = self.project / ".cursor/skills/statistical-analysis/notes"
        edit.write_text("mine")
        with self.assertRaisesRegex(ValueError, "Local edits"):
            b.project("off", self.project, "cursor", *bundle)
        self.assertEqual(edit.read_text(), "mine")

    def test_links_and_home_are_refused(self):
        pair = self.build("peer-review")
        with self.assertRaises(ValueError):
            b.project("on", Path.home(), "codex", *pair, dry_run=True)
        (self.project / ".agents").symlink_to(self.path, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "Linked"):
            b.project("on", self.project, "codex", *pair)

    def test_tampering_and_traversal(self):
        self.build("replication")
        for key in ("skills/critical-code-reviewer/SKILL.md", "skills/critical-code-reviewer/../file", "WORKFLOW.md"):
            changed = self.path / (key.split("/")[-1] + ".zip")
            with zipfile.ZipFile(self.path / "replication.zip") as src, zipfile.ZipFile(changed, "x") as dst:
                for entry in src.namelist():
                    if entry != key:
                        dst.writestr(entry, src.read(entry))
                dst.writestr(key, "changed")
            with self.assertRaises(ValueError):
                b.load(changed)
        with self.assertRaises(ValueError):
            b.plan(self.data, skills=["unreviewed"])

    def test_extracted_guide_must_match_plan(self):
        self.build("replication")
        folder = self.path / "unpacked"
        with zipfile.ZipFile(self.path / "replication.zip") as source:
            source.extractall(folder)
        b.load(folder)
        with (folder / "WORKFLOW.md").open("a") as guide:
            guide.write("Unexpected extra step")
        with self.assertRaisesRegex(ValueError, "WORKFLOW.md"):
            b.load(folder)

    def test_failed_activation_rolls_back(self):
        pair = self.build("literature-review")
        with patch.object(Path, "replace", side_effect=OSError("disk full")), self.assertRaises(OSError):
            b.project("on", self.project, "codex", *pair)
        self.assertFalse(list((self.project / ".agents/skills").iterdir()))
        self.assertFalse(b.project("status", self.project, "codex")["active"])

    def test_portable_agent_and_standalone_manager(self):
        app = self.path / "skill-finder.pyz"
        b.portable(app, self.data, w.guides())

        def call(exe, *args, stdin=None):
            return json.loads(
                subprocess.check_output([sys.executable, "-IBS", str(exe), *args], text=True, input=stdin)
            )

        plan = call(app, "plan", "replication", "--query", "Arbor")
        self.assertTrue(plan["references"])
        archive = self.path / "result.zip"
        call(app, "pack", "--manifest", "-", "--output", archive, stdin=json.dumps(plan))
        with zipfile.ZipFile(archive) as source:
            source.extractall(self.path / "unpacked")
        local = self.path / "unpacked/bundle.py"
        self.assertEqual(call(local, "inspect"), plan)
        self.assertTrue(call(local, "on", "--project", self.project)["added"])
        self.assertTrue(call(app, "off", "replication", "--project", self.project)["disabled"])
        self.assertTrue(call(app, "on", "experimentation", "--project", self.project)["added"])
        self.assertIn("experimentation", call(app, "status", "--project", self.project)["plans"])
        self.assertTrue(call(app, "off", "experimentation", "--project", self.project)["disabled"])


class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.db = catalog.database(":memory:")
        self.addCleanup(self.db.close)

    def test_science_query_regressions(self):
        for line in [
            "import statistics",
            'backstory="PhD in statistics"',
            "Never:\n- Dispatch analysts in parallel",
        ]:
            r = w.detect("Spawn a reviewer agent.\n" + line)
            self.assertNotIn("Statistical analysis", r["tags"].get("Task", {}))
            self.assertNotIn("Parallel", r["tags"].get("Architecture", {}))
        rows = w.snapshot(self.db, [])[0]
        for query, title in [
            ("experimental design", "Arbor"),
            ("systematic review", "Co-STORM"),
            ("reproduce a published analysis", "Scholar Code Review"),
            ("Can a second agent check my statistical analysis?", "Scholar Analyze"),
        ]:
            self.assertIn(title, [r["name"] for r in w.search(rows, query)])

    def test_repo_map_is_revision_bound(self):
        r = w.profile(
            "lab/test",
            "a" * 40,
            "src/guide.md",
            w.detect("Spawn an analyst agent. See ./role.md and worker.yaml."),
        )
        for p, rev in [("src/role.md", "a"), ("agents/worker.yaml", "a"), ("src/worker.yaml", "b")]:
            self.db.execute(
                "INSERT INTO workflow_files VALUES(?,?,?,?,?,?)",
                ("lab/test", rev * 40, p, w.VERSION, None, "Unreviewed"),
            )
        research.annotate(self.db, [r])
        self.assertEqual([c["kind"] for c in r["connections"]], ["Explicit", "Inferred"])
        self.assertTrue(all("a" * 40 in c["source"] for c in r["connections"]))

    def test_explicit_study_import_and_deduplication(self):
        rows = w.snapshot(self.db, [])[0]
        report = dict(
            source=rows[0]["source"],
            reference="https://example.org/fixture",
            type="Local evaluation",
            metric="Fixture",
            baseline="One agent",
            design="Synthetic",
            result="Unknown",
            cost="Unknown",
            uncertainty="Unknown",
            replication="Unknown",
            failures="Unknown",
        )
        with self.assertRaises(ValueError):
            research.add_evidence(self.db, rows, [report, dict(report, source="unrelated")])
        self.assertFalse(w.snapshot(self.db, [])[0][0]["studies"])
        research.add_evidence(self.db, rows, [report, report])
        self.assertEqual(w.snapshot(self.db, [])[0][0]["studies"], [report])

    def test_private_text_index_is_not_in_primary_database(self):
        for name, license in [("lab/allowed", "MIT"), ("lab/unknown", "NOASSERTION")]:
            self.db.execute(
                "INSERT INTO repos(slug,metadata) VALUES(?,?)", (name, json.dumps(dict(license=license)))
            )
            self.db.execute(
                "INSERT INTO skills(slug,path,revision,active,evaluation) VALUES(?,?,?,1,?)",
                (name, "SKILL.md", "a" * 40, json.dumps(dict(blocked=[], problems=[]))),
            )
        index = sqlite3.connect(":memory:")
        self.addCleanup(index.close)
        self.assertEqual(
            research.index_text(self.db, index, lambda *a: "frozen protocol example", 3)["indexed"], 1
        )
        self.assertIn(
            "lab/allowed",
            index.execute("SELECT source FROM source_text WHERE source_text MATCH 'protocol'").fetchone()[0],
        )
        self.assertIsNone(
            self.db.execute("SELECT name FROM sqlite_master WHERE name='source_text'").fetchone()
        )

    def test_sources_list_accepts_repositories_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "repos.json"
            path.write_text('["https://other.example/repo"]')
            with self.assertRaises(ValueError), contextlib.redirect_stdout(io.StringIO()):
                w.scan(
                    self.db,
                    catalog.argparse.Namespace(
                        indexed=False, documents=5, repos=1, repo=[], query="", sources=path
                    ),
                    catalog,
                )
