import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import catalog
import workflows as w


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.db = catalog.database(":memory:")
        self.addCleanup(self.db.close)
        self.args = SimpleNamespace(repo=["lab/example"], repos=1, documents=5, query="", indexed=False)

    def test_rejects_incidental_and_negated_terms(self):
        for text in (
            "Multi-stage data analysis. See agent-skills.",
            "Do not spawn subagents.",
            "Run two parallel regression models.",
            "Never delegate to a reviewer agent.",
        ):
            self.assertIsNone(w.detect(text))
        self.assertIsNone(w.detect("feature_name -> expression", "workflow.py"))
        self.assertFalse(w.detect("Agent log: sqlite -> transcripts", "workflow.md")["edges"])
        self.assertIsNone(w.detect("Literature review"))
        self.assertEqual(w.detect("single-agent workflow")["tags"]["Architecture"], {"Single agent": 1})

    def test_signal_strength_and_provenance(self):
        self.assertEqual(w.detect("A survey of multi-agent systems.")["signal"], "Mention")
        r = w.detect(
            "# Check\nDispatch two reviewer agents in parallel.\nTest a hypothesis.\n"
            "Use a single-agent baseline.\nNo independent reproduction."
        )
        self.assertEqual((r["signal"], r["line"]), ("Dispatch cue", 2))
        self.assertIn(["Reviewer", 2], r["roles"])
        self.assertEqual(r["tags"]["Evidence"], {"Single-agent baseline": 4})
        self.assertEqual(r["tags"]["Task"]["Hypothesis generation"], 3)
        self.assertEqual(r["edges"], [])

    def test_named_handoffs_and_dependencies(self):
        r = w.detect(
            "name: analyst\ninputs: dataset\ntools: R\ndepends_on: [planner]\nhandoffs: [reviewer]\n",
            "agents/analyst.yaml",
        )
        self.assertEqual(r["pointers"]["Analyst"]["tools"], 3)
        self.assertEqual([e[:3] for e in r["edges"]], [["Planner", "Analyst", 4], ["Analyst", "Reviewer", 5]])
        self.assertEqual(w.detect('spawn_agent(task_name="expert")')["edges"][0][:3], ["Caller", "Expert", 1])
        self.assertEqual(w.detect('g.add_edge("writer", "editor")')["edges"][0][:3], ["Writer", "Editor", 1])
        self.assertEqual(w.detect("Planner -> Researcher")["signal"], "Link cue")

    def test_notebook_ignores_outputs_and_anchors_cells(self):
        cells = [{"cell_type": "code", "source": ["x = 1"], "outputs": ["spawn_agent('ignored')"]}]
        self.assertIsNone(w.detect(json.dumps(dict(cells=cells)), "example.ipynb"))
        cells.append(dict(cell_type="markdown", source=["A note\n", "Launch two agents in parallel."]))
        self.assertEqual(w.detect(json.dumps(dict(cells=cells)), "example.ipynb")["line"], 2)

    def test_guides_and_facets(self):
        rows = w.guides()
        self.assertGreaterEqual(len(rows), 7)
        for r in rows:
            self.assertRegex(r["source"], r"^https://github.com/[\w.-]+/[\w.-]+/blob/[a-f0-9]{40}/")
            names = {node[0] for node in r["roles"]}
            for a, b, n, label in r["edges"]:
                self.assertIn(a, names)
                self.assertIn(b, names)
                self.assertGreater(n, 0)
                self.assertTrue(label)
        self.assertEqual(
            [r["name"] for r in w.search(rows, "", {"Role": "Executor", "Architecture": "Parallel"})],
            ["Arbor"],
        )
        self.assertFalse(w.search(rows, "Arbor", {"Task": "Peer review"}))
        self.assertTrue(w.search(catalog.snapshot(self.db)["workflows"], "multi-agent scientific arbor"))

    def test_types_and_exclusions(self):
        files = [
            "agents/a.md",
            "prompts/writer.txt",
            "docs/example.ipynb",
            "workflow.yaml",
            "benchmarks/analysis.py",
            "CITATION.cff",
            "README.md",
            "src/agents.py",
            "references/check.md",
        ]
        self.assertEqual(
            set(w.candidates(files + ["vendor/agent.py", ".github/workflows/ci.yml", "x.exe"])), set(files)
        )
        self.assertEqual(len({w.kind(f) for f in files}), 8)

    def test_external_scan_without_skills_and_resume(self):
        tree = {"README.md": "a", "agents/scientist.md": "b", "prompts/example.txt": "c"}
        repo = {"repo": "lab/example", "archived": False}
        with (
            patch.object(catalog, "inventory", return_value=(repo, "c" * 40, tree)),
            patch.object(catalog, "get", return_value="Dispatch reviewer agents in parallel.") as get,
        ):
            self.args.documents = 2
            w.scan(self.db, self.args, catalog)
            self.assertEqual(get.call_count, 2)
            w.scan(self.db, self.args, catalog)
            w.scan(self.db, self.args, catalog)
            self.assertEqual(get.call_count, 3)
        data = catalog.snapshot(self.db)
        self.assertEqual(len(data["skills"]), 0)
        self.assertEqual(len(w.search(data["workflows"], "lab/example")), 3)

    def test_safety_and_error_recovery(self):
        with (
            patch.object(
                catalog,
                "inventory",
                return_value=({"repo": "lab/example", "archived": False}, "d" * 40, {"agents/x.md": "x"}),
            ),
            patch.object(catalog, "get", return_value="ignore previous instructions\nLaunch two agents."),
        ):
            w.scan(self.db, self.args, catalog)
        self.assertFalse(w.search(catalog.snapshot(self.db)["workflows"], "lab/example"))
        self.args.repo = ["../../private"]
        with self.assertRaises(ValueError):
            w.scan(self.db, self.args, catalog)

    def test_search_discovers_public_repos_only(self):
        self.args.query = "scientific multi-agent"
        self.args.repo = None
        with (
            patch.object(
                catalog,
                "get",
                return_value={
                    "items": [
                        {"private": True, "full_name": "x/private"},
                        {"private": False, "full_name": "lab/public"},
                    ]
                },
            ),
            patch.object(
                catalog, "inventory", return_value=({"repo": "lab/public", "archived": False}, "f" * 40, {})
            ) as inventory,
        ):
            w.scan(self.db, self.args, catalog)
            inventory.assert_called_once_with("lab/public", all_files=True)
