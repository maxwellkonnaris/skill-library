import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import catalog
import publications as pub
import research
import workflows


TITLE = "Multi-agent data analysis with peer debate"
ATOM = f"""<feed xmlns="http://www.w3.org/2005/Atom">
<entry><id>http://arxiv.org/abs/2501.12345v2</id><title>{TITLE}</title>
<published>2025-01-01</published>
<summary>A coordinator improved accuracy by 10% over a single-agent baseline.</summary>
</entry></feed>"""
STAMP = "2026-12-29T00:00:00Z"


class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.db = catalog.database(":memory:")
        self.addCleanup(self.db.close)

    def papers(self):
        return pub.snapshot(self.db, workflows.guides())

    def test_four_providers_keep_provenance_without_conferring_evidence(self):
        doi = "10.48550/arXiv.2501.12345"
        responses = [
            ATOM,
            json.dumps(
                {
                    "results": [
                        dict(
                            id="https://openalex.org/W1",
                            title="Data analysis",
                            doi="https://doi.org/" + doi,
                            abstract_inverted_index={"agents": [1], "Multiple": [0], "discuss": [2]},
                        )
                    ]
                }
            ),
            json.dumps(
                {
                    "message": {
                        "items": [
                            dict(DOI="10.1/other", title=[TITLE], abstract="https://github.com/Lab/Project.")
                        ]
                    }
                }
            ),
            json.dumps(
                {"resultList": {"result": [dict(source="MED", id="15", title=TITLE, doi="10.1/other")]}}
            ),
        ]
        with patch.object(pub, "fetch", side_effect=responses):
            report = pub.collect(self.db, "data analysis", STAMP)
        self.assertEqual(report["counts"], dict.fromkeys(pub.PROVIDERS, 1))
        hits = research.find_papers(self.papers(), "peer debate", "candidates")
        self.assertEqual(hits["total"], 1)
        paper = hits["papers"][0]
        self.assertNotIn("study", paper)
        self.assertEqual(len(paper["origins"]), 4)
        self.assertEqual(paper["repositories"], ["Lab/Project"])
        self.assertIn("Hierarchical", paper["architectures"])
        self.assertIn("Single-agent comparison", paper["cues"])
        self.assertIn("10%", paper["excerpts"][0])

    def test_arxiv_html_only_and_metadata_refresh_preserves_links(self):
        body = (
            '<a href="https://github.com/Team/Code/tree/main">repo</a> https://github.com/arxiv/html_feedback'
        )
        with (
            patch.object(pub.time, "sleep"),
            patch.object(pub, "fetch", side_effect=[ATOM, body, ATOM]) as get,
        ):
            for pages in [1, 0]:
                report = pub.collect(self.db, "data analysis", STAMP, ["arxiv"], pages=pages)
                self.assertEqual(report["repositories"], ["Team/Code"])
            self.assertEqual(get.call_args_list[1].args, ("https://arxiv.org/html/2501.12345v2",))
        self.assertEqual(self.db.execute("SELECT count(*) FROM paper_hits").fetchone()[0], 1)

    def test_provider_failure_does_not_disclose_key_or_drop_successes(self):
        with patch.object(pub, "fetch", side_effect=[ATOM, OSError("secret")]):
            report = pub.collect(self.db, "data analysis", STAMP, ["arxiv", "openalex"])
        self.assertNotIn("secret", json.dumps(report))
        self.assertIn("openalex", report["errors"])
        with patch.object(pub, "fetch", return_value="<invalid"):
            self.assertFalse(pub.collect(self.db, "data analysis", STAMP, ["arxiv"])["counts"])
        self.assertEqual(research.find_papers(self.papers(), scope="candidates")["total"], 1)

    def test_bounds_and_untrusted_inputs(self):
        for address in [
            "http://arxiv.org/html/1234.12345",
            "https://example.org/",
            "https://arxiv.org/html/../../",
        ]:
            with self.assertRaises(ValueError):
                pub.fetch(address)
        self.assertEqual(
            pub.links(
                "https://github.com/orgs/lab https://github.com/user/../bad https://github.com.evil/t/a"
            ),
            [],
        )
        for args in [dict(limit=51), dict(pages=11)]:
            with self.assertRaises(ValueError):
                pub.collect(self.db, "data", STAMP, **args)
        with patch.object(pub, "fetch", return_value=ATOM.replace(TITLE, "A single-agent data analysis")):
            self.assertEqual(pub.collect(self.db, "data analysis", STAMP, ["arxiv"])["counts"]["arxiv"], 0)

    def test_reviewed_reports_remain_pinned_and_independent_is_explicit(self):
        data = catalog.snapshot(self.db)
        studies = [p for p in data["papers"] if "study" in p]
        self.assertGreaterEqual(len(studies), 7)
        self.assertEqual(len(studies), self.db.execute("SELECT count(*) FROM reviewed_studies").fetchone()[0])
        profiles = {r["source"]: r for r in data["workflows"]}
        for paper in studies:
            study = paper["study"]
            self.assertIn(study, profiles[paper["source"]]["studies"])
            for key in (
                "design",
                "metric",
                "result",
                "baseline",
                "cost",
                "uncertainty",
                "replication",
                "failures",
                "outcomes",
            ):
                self.assertTrue(study[key])
        result = research.find_papers(studies, "FunkSVD", "independent")
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["papers"][0]["study"]["outcomes"]["execution_failures"], 5)
        self.assertEqual(research.find_papers(studies, "CMBAgent", "independent")["total"], 0)
        measured = research.find_papers(studies, measure="Measured cost", architecture="Sequential")
        self.assertIn("Agent Laboratory", {p["workflow"] for p in measured["papers"]})
        self.assertNotIn("Multiagent debate", {p["workflow"] for p in measured["papers"]})

    def test_title_alone_cannot_promote_or_change_a_reviewed_paper(self):
        title = "Multi-Agent System for Cosmological Parameter Analysis"
        fake = ATOM.replace(TITLE, title).replace("A coordinator", "https://github.com/other/project")
        with patch.object(pub, "fetch", return_value=fake):
            pub.collect(self.db, "cosmological", STAMP, ["arxiv"])
        rows = research.find_papers(self.papers(), "cosmological")["papers"]
        self.assertEqual(len(rows), 2)
        self.assertFalse(rows[0]["origins"])
        self.assertNotIn("study", rows[1])
        with patch.object(pub, "fetch", return_value=fake.replace("2501.12345v2", "2412.00431v1")):
            pub.collect(self.db, "cosmological", STAMP, ["arxiv"])
        paper = research.find_papers(self.papers(), "cosmological", "reviewed")["papers"][0]
        self.assertEqual(len(paper["origins"]), 1)
        self.assertEqual(paper["repositories"], ["CMBAgents/cmbagent"])

    def test_export_and_offline_agent_agree(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "snapshot"
            with patch("builtins.print"):
                catalog.export(self.db, out)
            records = json.loads((out / "papers.json").read_text())
            result = subprocess.check_output(
                [sys.executable, str(out / "skill-finder.pyz"), "papers", "debate", "--scope", "independent"]
            )
            self.assertEqual(json.loads(result), research.find_papers(records, "debate", "independent"))
            self.assertGreater(json.loads(result)["total"], 0)
