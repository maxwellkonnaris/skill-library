import datetime as dt
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import catalog
import trending as t


STAMP = "2024-03-02T12:00:00+00:00"


def page(period, repo="Lab/Research"):
    label = t.PERIODS[period]
    return f"""<title>Trending  repositories on GitHub {label} · GitHub</title>
        <article class="Box-row extra"><a href="/sponsors/lab">Sponsor</a>
        <h2><a href="/{repo}">repo</a></h2><p>99 stars {label}</p>
        <span>1,203 stars {label}</span></article>"""


def source(address, *args):
    if address == t.PAGES["monthly"]:
        return page("monthly")
    if address == t.PAGES["daily"]:
        return page("daily", "Lab/Today")
    if address.endswith("/commits/HEAD"):
        return {"sha": "b" * 40}
    assert "/" + "b" * 40 + "/archive/repository/" in address
    assert address.endswith("/%28null%29.json")
    return json.dumps(
        {"date": address.split("/")[-2], "language": None, "list": ["LAB/research", "Other/Earlier"]}
    )


class TrendingTests(unittest.TestCase):
    def setUp(self):
        self.db = catalog.database(":memory:")
        self.addCleanup(self.db.close)

    def test_parser_checks_period_and_links(self):
        html = page("monthly")
        self.assertEqual(t.parse(html, "monthly"), [dict(repo="Lab/Research", rank=1, stars=1203)])
        for bad in (
            page("daily"),
            html[:-10],
            page("monthly", "../attack"),
            page("monthly", "a/b/issues"),
            html + page("monthly", "lab/research"),
            "<title>this month</title>",
        ):
            with self.assertRaises(ValueError):
                t.parse(bad, "monthly")
        with self.assertRaises(ValueError):
            catalog.get("https://github.com/trending?since=weekly")

    def test_month_history_merges_origins_and_preserves_pins(self):
        self.db.execute(
            "INSERT INTO repos(slug,origins,revision) VALUES(?,?,?)",
            ("lab/research", '["watchlist"]', "saved"),
        )
        report = t.collect(self.db, source, STAMP)
        self.assertEqual(report["coverage"]["repositories"], 3)
        self.assertEqual(report["coverage"]["days"], 2)
        self.assertFalse(report["errors"])
        record = self.db.execute("SELECT * FROM repos WHERE slug='lab/research'").fetchone()
        self.assertEqual(record["revision"], "saved")
        self.assertEqual(
            json.loads(record["origins"]), ["github-trending-daily", "github-trending-monthly", "watchlist"]
        )
        self.assertEqual(list(t.priority(self.db)), ["lab/research", "lab/today", "other/earlier"])
        history = t.snapshot(self.db, STAMP)["2024-03"]
        archived = history["daily"]["2024-03-01"]
        self.assertIsNone(archived["rows"][1]["stars"])
        self.assertIn("/blob/" + "b" * 40 + "/", archived["source"])
        cached = Mock(side_effect=AssertionError("unexpected request"))
        t.collect(self.db, cached, STAMP)
        cached.assert_not_called()
        t.collect(self.db, source, "2024-03-03T01:00:00Z")
        later = t.snapshot(self.db, "2024-03-03T01:00:00Z")["2024-03"]
        self.assertEqual(len(later["monthly"]), 2)
        self.assertEqual(later["monthly"]["2024-03-02"], history["monthly"]["2024-03-02"])

    def test_gaps_are_reported_and_retried(self):
        def invalid(address, *args):
            if "raw.githubusercontent" in address:
                return json.dumps({"date": "2024-03-01", "language": "Python", "list": ["wrong/repo"]})
            return source(address, *args)

        report = t.collect(self.db, invalid, STAMP)
        self.assertEqual(report["coverage"]["missing"], ["2024-03-01"])
        self.assertNotIn("wrong/repo", t.priority(self.db))
        retry = Mock(side_effect=source)
        self.assertFalse(t.collect(self.db, retry, STAMP)["coverage"]["missing"])
        self.assertEqual(retry.call_count, 2)

    def test_calendar_rollover_and_historical_backfill(self):
        first = dt.date(2024, 3, 1)
        for bad in ("2024-04", "2024-00", "2024-1", "not-a-month"):
            with self.assertRaises(ValueError):
                t.dates(bad, first)

        def archive(address, *args):
            self.assertNotIn(address, t.PAGES.values())
            return source(address, *args)

        report = t.collect(self.db, archive, STAMP, "2024-02")
        self.assertEqual(report["coverage"]["days"], 29)
        self.assertEqual(report["coverage"]["monthly_dates"], [])
        db = catalog.database(":memory:")
        self.addCleanup(db.close)
        t.collect(db, source, "2024-02-28T04:00:00Z")
        t.collect(db, source, STAMP)
        self.assertEqual(t.snapshot(db, STAMP)["2024-02"]["coverage"]["days"], 29)

    def test_archive_can_fill_daily_outage_but_never_invents_monthly_rankings(self):
        def unavailable(address, *args):
            if address in t.PAGES.values():
                raise OSError("offline")
            return source(address, *args)

        report = t.collect(self.db, unavailable, STAMP)
        self.assertEqual(len(report["errors"]), 2)
        self.assertEqual(report["coverage"]["days"], 2)
        self.assertEqual(report["coverage"]["monthly_dates"], [])
        self.assertEqual(t.collect(self.db, source, STAMP)["coverage"]["monthly_dates"], ["2024-03-02"])

    def test_resume_prioritizes_monthly_candidates_within_budget(self):
        cfg = {"catalog": {"repositories_per_run": 10, "workers": 1, "documents_per_run": 0}}
        args = SimpleNamespace(repo=None, repos=None, documents=None, resume=True)
        self.db.execute("INSERT INTO repos(slug,origins) VALUES('previous/entry','[]')")
        with (
            patch.object(catalog, "get", side_effect=source),
            patch.object(catalog, "now", return_value=STAMP),
            patch.object(
                catalog, "inventory", side_effect=lambda slug: ({"repo": slug}, "a" * 40, [])
            ) as inspect,
        ):
            catalog.crawl(self.db, args, cfg)
        self.assertEqual([call.args[0] for call in inspect.call_args_list], ["previous/entry", "lab/research"])
        status = t.snapshot(self.db, STAMP)["2024-03"]["inspection"]
        self.assertEqual(status["lab/research"], "inspected")
        self.assertEqual(status["lab/today"], "queued")
        self.assertEqual(self.db.execute("SELECT count(*) FROM repos").fetchone()[0], 4)

    def test_trending_cap_preserves_skill_order_including_rechecks_and_mixed_origins(self):
        for resume in (True, False):
            for budget in (1, 9, 10, 19, 20):
                with self.subTest(resume=resume, budget=budget):
                    db = catalog.database(":memory:")
                    self.addCleanup(db.close)
                    args = SimpleNamespace(repo=None, resume=resume, repos=budget, documents=0)
                    db.executemany(
                        "INSERT INTO repos(slug,origins) VALUES(?,?)",
                        [(f"skill/repo{i}", '["watchlist"]') for i in range(30)],
                    )
                    db.execute("UPDATE repos SET attempted=? WHERE slug='skill/repo0'", (STAMP,))
                    baseline = catalog.skill_queue(db, args, {}, budget)
                    t.store(
                        db, STAMP[:10], "monthly", "source",
                        [{"repo": r} for r in ["skill/repo1", "new/a", "new/b", "new/c"]], STAMP,
                    )
                    with (
                        patch.object(catalog, "seed", return_value=({}, None)),
                        patch.object(
                            catalog, "inventory", side_effect=lambda slug: ({"repo": slug}, "a" * 40, [])
                        ) as inspect,
                    ):
                        catalog.crawl(db, args, {"catalog": {"workers": 1}})
                    count = budget // 10
                    queue = [call.args[0] for call in inspect.call_args_list]
                    self.assertEqual(queue, baseline[:budget - count] + ["new/a", "new/b"][:count])

    def test_trending_inventory_limit_does_not_abort_skill_crawl(self):
        t.collect(self.db, source, STAMP)
        args = SimpleNamespace(repo=None, resume=True, repos=10, documents=0)
        with patch.object(catalog, "inventory", side_effect=RuntimeError("rate limit")):
            catalog.crawl(self.db, args, {"catalog": {"workers": 1}})
        summary = catalog.snapshot(self.db)["summary"]
        self.assertIn("rate limit", str(summary["optional_errors"]["trending_repositories"]))

    def test_failed_inspections_remain_visible_and_do_not_block_workflow_scans(self):
        t.collect(self.db, source, STAMP)
        self.db.execute("UPDATE repos SET checked=?,attempted=?", (STAMP, STAMP))
        self.db.execute("UPDATE repos SET error='incomplete tree' WHERE slug='lab/research'")
        self.assertEqual(t.snapshot(self.db, STAMP)["2024-03"]["inspection"]["lab/research"], "unavailable")
        with (
            patch.object(catalog, "database", return_value=self.db),
            patch.object(catalog, "crawl"),
            patch.object(catalog.workflows, "scan") as scan,
            patch.object(sys, "argv", ["catalog.py", "--db", ":memory:", "crawl", "--resume"]),
        ):
            catalog.main()
            self.assertEqual(scan.call_args.args[1].repo[-2:], ["lab/today", "other/earlier"])

    def test_scoped_crawl_does_not_expand_sources(self):
        cfg = {"catalog": {"repositories_per_run": 0, "workers": 1, "documents_per_run": 0}}
        for opts in ({"repos": 0}, {"documents": 0}, {"skills_only": True}):
            args = SimpleNamespace(
                **dict({"repo": None, "repos": None, "documents": None, "resume": True}, **opts)
            )
            with patch.object(t, "collect") as collect:
                catalog.crawl(self.db, args, cfg)
                collect.assert_not_called()
