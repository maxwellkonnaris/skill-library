import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[1]
# Windows' system bash.exe launches WSL. Run the checked workflow with Git Bash.
BASH = Path(os.environ["ProgramFiles"]) / "Git/bin/bash.exe" if os.name == "nt" else "bash"
sys.path.insert(0, str(ROOT / "scripts"))
import sync
from common import check_library, check_license, license_name


class LicenseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.repo = self.root / "upstream"
        self.src = self.repo / "skills/demo"
        self.src.mkdir(parents=True)
        self.dest = self.root / "skills/demo"
        self.lock = self.root / "skills.lock.json"
        self.mit = (ROOT / "LICENSE").read_text()
        self.apache = (ROOT / "skills/scientific-problem-selection/LICENSE.txt").read_text()
        (self.root / "LICENSE").write_text(self.mit)
        (self.src / "SKILL.md").write_text("---\nname: demo\ndescription: Test a skill\n---\n")
        source = {"name": "demo", "repo": "example/library", "path": "skills/demo"}
        (self.root / "sources.yaml").write_text(yaml.safe_dump({"skills": [source]}))

    def run_sync(self, commit="abc", date="2026-01-01"):
        with patch.multiple(sync, ROOT=str(self.root), LOCK=str(self.lock), SKILLS=str(self.dest.parent)), \
                patch.object(sync, "fetch_repo", return_value=(str(self.repo), commit, date)):
            sync.main()

    def test_unchanged_upstream_content_only_writes_report(self):
        (self.repo / "LICENSE").write_text(self.mit)
        finder = self.dest.parent / "skill-finder"
        finder.mkdir(parents=True)
        (finder / "SKILL.md").write_text("---\nname: skill-finder\ndescription: Find a skill\n---\n")
        config = self.root / "sources.yaml"
        entries = yaml.safe_load(config.read_text())
        entries["skills"].append({"name": "skill-finder", "local": True})
        config.write_text(yaml.safe_dump(entries))
        self.run_sync()
        def inventory():
            paths = [self.lock, self.root / "CATALOG.md", *self.dest.parent.rglob("*")]
            return {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in paths if p.is_file()}
        before = inventory()
        self.assertIn(finder / "references/catalog.md", before)
        with patch.object(sync, "write_catalog", side_effect=AssertionError("unnecessary rewrite")):
            self.run_sync("def", "2026-03-01")
        self.assertEqual(inventory(), before)
        self.assertIn("1 unchanged", (self.root / "reports/sync-report.md").read_text())
        self.assertEqual(json.loads(self.lock.read_text())["demo"]["commit"], "abc")

    def test_changed_sibling_keeps_unchanged_pin(self):
        (self.repo / "LICENSE").write_text(self.mit)
        self.run_sync()
        original = json.loads(self.lock.read_text())["demo"]
        sibling = self.src.parent / "second"
        sibling.mkdir()
        (sibling / "SKILL.md").write_text((self.src / "SKILL.md").read_text().replace("demo", "second"))
        config = self.root / "sources.yaml"
        entries = yaml.safe_load(config.read_text())
        entries["skills"].append({"name": "second", "repo": "example/library", "path": "skills/second"})
        config.write_text(yaml.safe_dump(entries))
        self.run_sync("def", "2026-03-01")
        updated = json.loads(self.lock.read_text())
        self.assertEqual(updated["demo"], original)
        self.assertEqual(updated["second"]["commit"], "def")
        catalog = (self.root / "CATALOG.md").read_text()
        self.assertIn("tree/abc/skills/demo", catalog)
        self.assertIn("tree/def/skills/second", catalog)

    def test_category_edits_and_independent_catalog_repairs(self):
        (self.repo / "LICENSE").write_text(self.mit)
        finder = self.dest.parent / "skill-finder"
        finder.mkdir(parents=True)
        (finder / "SKILL.md").write_text("---\nname: skill-finder\ndescription: Find skills\n---\n")
        config = self.root / "sources.yaml"
        entries = yaml.safe_load(config.read_text())
        entries["skills"].append({"name": "skill-finder", "local": True})
        config.write_text(yaml.safe_dump(entries))
        self.run_sync()
        expected = json.loads(self.lock.read_text())
        for s, cat in zip(entries["skills"], ["New category", "Local category"]):
            s["category"] = cat
            expected[s["name"]]["category"] = cat
        config.write_text(yaml.safe_dump(entries))
        self.run_sync("def", "2026-03-01")
        self.assertEqual(json.loads(self.lock.read_text()), expected)
        files = [self.root / "CATALOG.md", finder / "references/catalog.md"]
        generated = files[0].read_bytes()
        self.assertIn(b"## New category", generated)
        self.assertIn(b"## Local category", generated)
        self.assertEqual(files[1].read_bytes(), generated)
        for path in files:
            path.write_text("stale")
            with patch.object(sync, "write_catalog", wraps=sync.write_catalog) as write:
                self.run_sync()
                write.assert_called_once_with(path, generated)
            self.assertEqual(path.read_bytes(), generated)

    def test_identical_files_at_new_repo_path_or_ref_repin_only_the_source(self):
        (self.repo / "LICENSE").write_text(self.mit)
        self.run_sync()
        expected = json.loads(self.lock.read_text())["demo"]
        expected["synced"] = "2020-01-01"
        self.lock.write_text(json.dumps({"demo": expected}))
        config = self.root / "sources.yaml"
        entries = yaml.safe_load(config.read_text())
        shutil.copytree(self.src, self.repo / "moved")
        for i, (key, val) in enumerate([("repo", "new/library"), ("path", "moved"), ("ref", "next")], 1):
            entries["skills"][0][key] = val
            config.write_text(yaml.safe_dump(entries))
            commit, date = f"commit{i}", f"2026-03-0{i}"
            expected.update({key: val}, commit=commit, commit_date=date)
            with patch.object(shutil, "copytree", side_effect=AssertionError("unexpected skill copy")):
                self.run_sync(commit, date)
            self.assertEqual(json.loads(self.lock.read_text())["demo"], expected)
            self.assertIn(f'new/library/tree/{commit}/{expected["path"]}', (self.root / "CATALOG.md").read_text())

    def test_sync_issues_are_single_line_warnings_and_reach_the_job_summary(self):
        (self.repo / "LICENSE").write_text(self.mit)
        self.run_sync()
        lock = self.lock.read_bytes()
        config = self.root / "sources.yaml"
        entries = yaml.safe_load(config.read_text())
        entries["skills"].extend([
            dict(name="gone", repo="example/library", path="missing"),
            dict(name="bad\r\n::error::injected%0A", repo="other/library", path="missing"),
        ])
        config.write_text(yaml.safe_dump(entries))
        def fetch(repo, ref):
            if repo == "other/library":
                raise subprocess.CalledProcessError(1, "git", stderr="failed %0A::warning::extra")
            return str(self.repo), "def", "2026-03-01"
        with (patch.multiple(sync, ROOT=str(self.root), LOCK=str(self.lock), SKILLS=str(self.dest.parent)),
              patch.object(sync, "fetch_repo", side_effect=fetch),
              patch.object(sync, "check_license", side_effect=ValueError("blocked\r\n::error::injected%0D")),
              patch.dict(os.environ, GITHUB_ACTIONS="true"), patch("sys.stdout", new_callable=io.StringIO) as log):
            sync.main()
        lines = [line for line in log.getvalue().splitlines() if line.startswith("::")]
        self.assertEqual(len(lines), 3)
        self.assertTrue(all(line.startswith("::warning::") for line in lines))
        self.assertIn("demo (blocked)", lines[0])
        self.assertIn("blocked%0D%0A::error::injected%250D", lines[0])
        self.assertIn("bad%0D%0A::error::injected%250A (fetch failed)", lines[1])
        self.assertIn("failed %250A::warning::extra", lines[1])
        self.assertIn("gone (missing upstream)", lines[2])
        self.assertEqual(self.lock.read_bytes(), lock)
        workflow = yaml.safe_load((ROOT / ".github/workflows/sync.yml").read_text())
        step = next(s for s in workflow["jobs"]["sync"]["steps"] if "GITHUB_STEP_SUMMARY" in s.get("run", ""))
        self.assertEqual(step["if"], "always()")
        summary = self.root / "summary"
        subprocess.run([BASH, "-c", step["run"]], cwd=self.root, check=True,
                       env={**os.environ, "GITHUB_STEP_SUMMARY": str(summary)})
        self.assertEqual(summary.read_bytes(), (self.root / "reports/sync-report.md").read_bytes())

    def test_sync_workflow_ignores_report_only_changes(self):
        workflow = yaml.safe_load((ROOT / ".github/workflows/sync.yml").read_text())
        steps = workflow["jobs"]["sync"]["steps"]
        guard = next(s for s in steps if s.get("id") == "library")
        create = next(s for s in steps if "create-pull-request" in s.get("uses", ""))
        self.assertEqual(create["if"], "steps.library.outputs.changed == 'true'")
        output = self.root / "step-output"
        output.touch()
        subprocess.run(["git", "init", "-q", "--template="], cwd=self.root, check=True)
        def run_guard():
            subprocess.run([BASH, "-c", guard["run"]], cwd=self.root, check=True,
                           env={**os.environ, "GITHUB_OUTPUT": str(output)})
            return output.read_text()
        (self.root / "reports").mkdir()
        (self.root / "reports/sync-report.md").write_text("Updated date")
        self.assertEqual(run_guard(), "")
        self.dest.mkdir(parents=True)
        (self.dest / "SKILL.md").write_text("New skill")
        self.assertEqual(run_guard(), "changed=true\n")

    def test_full_terms(self):
        self.assertEqual(license_name(self.mit), "MIT")
        self.assertEqual(license_name(self.apache), "Apache-2.0")
        for text in ["MIT License", "CC BY-NC 4.0", self.mit + "Noncommercial only", self.apache[:2000]]:
            with self.subTest(text=text[:15]), self.assertRaises(ValueError):
                license_name(text)

    def test_apache_variants_with_and_without_closing_notice(self):
        terms, marker, tail = self.apache.partition("END OF TERMS AND CONDITIONS")
        original = " ".join(terms.split()) + "\n" + marker + tail
        revised = original.replace("intentionally submitted to Licensor", "intentionally submitted to the Licensor")
        alternate = revised.replace("received by Licensor", "received by the Licensor").replace(
            "NOTICE file, excluding those notices", "NOTICE file, excluding any notices")
        for text in (original, revised, alternate):
            terms, marker, notice = text.partition("END OF TERMS AND CONDITIONS")
            for closing in ("", notice, "\n" + notice[notice.index("Licensed under"):],
                            notice.split("Copyright ")[0]):
                with self.subTest(terms=terms[:20], closing=len(closing)):
                    self.assertEqual(license_name(terms + marker + closing), "Apache-2.0")
                    with self.assertRaises(ValueError):
                        license_name(terms.replace("royalty-free", "royalty-bearing") + marker + closing)
            with self.assertRaises(ValueError):
                license_name(text + " Extra terms.")

    def test_standard_grants_and_changed_clauses(self):
        self.assertEqual(license_name(self.mit.replace("MIT License", "The MIT License (MIT)")), "MIT")
        self.assertEqual(license_name(self.mit.replace("Permission is", "Copyright 2025 X\nPermission is")), "MIT")
        mit_zero = (self.mit.split(", subject to the following")[0] + ".\n\nTHE SOFTWARE IS PROVIDED"
                    + self.mit.split("THE SOFTWARE IS PROVIDED")[1])
        self.assertEqual(license_name(mit_zero.replace("MIT License", "MIT No Attribution")), "MIT-0")
        isc = """ISC License
Copyright 2026 Example
Permission to use, copy, modify, and/or distribute this software for any
purpose with or without fee is hereby granted, provided that the above
copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE."""
        self.assertEqual(license_name(isc), "ISC")
        for text in ("Extra clause\n" + self.mit, self.mit + "\nExtra clause",
                     self.mit.replace("free of charge", "free of charge, explicitly excluding any books"),
                     self.mit.replace("Maxwell Konnaris", "X. Noncommercial use only"),
                     self.mit.replace("Permission is", "Extra clause\nPermission is"),
                     "GPL", "AGPL", "MPL", "Creative Commons", "custom terms"):
            with self.subTest(text=text[:100]), self.assertRaises(ValueError):
                license_name(text)

    def test_parent_license_collection_stays_strict_for_sync(self):
        (self.repo / "LICENSE").write_text(self.mit)
        (self.repo / "LICENSES").mkdir()
        (self.repo / "LICENSES/MIT.txt").write_text(self.mit)
        with self.assertRaisesRegex(ValueError, "LICENSES"):
            check_license(self.src, self.repo)

    def test_standard_notices_and_headings_preserve_complete_terms(self):
        for notice in ("2020-2026 Example", "2020–2026 Example", "Example", "2026", ""):
            text = "## " + self.mit.replace("2026 Maxwell Konnaris", notice)
            self.assertEqual(license_name(text), "MIT")
            with self.assertRaises(ValueError):
                license_name(text.replace("free of charge", "for a fee"))
        for notice in ("2026 Example", "[yyyy] Example", "2021-2026 Example"):
            text = "# " + self.apache.replace("[yyyy] [name of copyright owner]", notice)
            self.assertEqual(license_name(text), "Apache-2.0")
            for changed in (text.replace("royalty-free", "royalty-bearing"),
                            text.replace("WITHOUT WARRANTIES", "WITH WARRANTIES")):
                with self.assertRaises(ValueError):
                    license_name(changed)

    def test_parent_directories_are_not_license_files(self):
        (self.repo / "third_party").mkdir()
        (self.src.parent / "license-auditor").mkdir()
        (self.repo / "COPYING").write_text(self.mit)
        (self.repo / "NOTICE").write_text("Notice")
        spdx, files = check_license(self.src, self.repo)
        self.assertEqual(spdx, "MIT")
        self.assertEqual(set(files), {"LICENSE", "NOTICE"})
        (self.repo / "LICENSES").mkdir()
        with self.assertRaisesRegex(ValueError, "LICENSES"):
            check_license(self.src, self.repo)

    def test_missing_ambiguous_or_conflicting(self):
        with self.assertRaisesRegex(ValueError, "missing license"):
            check_license(self.src, self.repo)
        (self.repo / "LICENSE").write_text(self.mit)
        (self.src / "LICENSE.txt").write_text(self.apache)
        self.assertEqual(check_license(self.src, self.repo), ("Apache-2.0", {}))
        (self.repo / "COPYING").write_text(self.apache)
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            check_license(self.src, self.repo)
        (self.src / "SKILL.md").write_text("---\nname: demo\nlicense: MIT\n---\n")
        with self.assertRaisesRegex(ValueError, "conflicts"):
            check_license(self.src)

    def test_nearest_parent_and_every_ancestor(self):
        (self.repo / "LICENSE").write_text(self.mit)
        closest = self.src.parent / "LICENSE.md"
        closest.write_text(self.apache)
        self.assertEqual(check_license(self.src, self.repo), ("Apache-2.0", {"LICENSE": closest}))
        (self.src / "LICENSE").write_text(self.mit)
        self.assertEqual(check_license(self.src, self.repo), ("MIT", {}))
        for path in (self.repo / "LICENSE", closest, self.src / "LICENSE"):
            with self.subTest(path=path):
                before = path.read_text()
                path.write_text(before + "\nExtra terms")
                with self.assertRaisesRegex(ValueError, "modified license"):
                    check_license(self.src, self.repo)
                path.write_text(before)

    def test_notices_cannot_replace_or_disguise_licenses(self):
        (self.repo / "THIRD_PARTY_NOTICES.txt").write_text(self.mit)
        with self.assertRaisesRegex(ValueError, "missing license"):
            check_license(self.src, self.repo)
        (self.repo / "LICENSE").write_text(self.mit)
        (self.src / "THIRD_PARTY_LICENSES").write_text("Unrecognized")
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            check_license(self.src, self.repo)

    def test_sync_preserves_notice_bytes(self):
        (self.repo / "LICENSE").write_text(self.mit)
        (self.src / "LICENSE").write_text(self.apache)
        (self.repo / "THIRD_PARTY_NOTICES").write_bytes(b"Parent\r\n")
        (self.src / "THIRD_PARTY_NOTICES").write_bytes(b"Local\n")
        self.run_sync()
        self.assertEqual((self.dest / "LICENSE").read_text(), self.apache)
        self.assertEqual((self.dest / "THIRD_PARTY_NOTICES").read_bytes(), b"Local\n")
        self.assertEqual((self.dest / "THIRD_PARTY_NOTICES-2").read_bytes(), b"Parent\r\n")
        check_library(self.root)

    def test_nested_terms_and_links(self):
        (self.repo / "LICENSE").write_text(self.mit)
        (self.src / "data").mkdir()
        (self.src / "data/COPYING").write_text("Restricted")
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            check_license(self.src, self.repo)
        (self.src / "link").symlink_to(self.repo / "LICENSE")
        with self.assertRaisesRegex(ValueError, "symlink"):
            check_license(self.src, self.repo)

    def test_upstream_only_change_and_blocked_update(self):
        license_file = self.repo / "LICENSE.md"
        license_file.write_text(self.mit)
        (self.repo / "NOTICE.txt").write_text("Original attribution")
        self.run_sync()
        self.assertEqual((self.dest / "NOTICE").read_text(), "Original attribution")
        original = self.lock.read_text()
        revised = self.mit.replace("Maxwell Konnaris", "Another Author")
        license_file.write_text(revised)
        self.run_sync()
        self.assertEqual((self.dest / "LICENSE").read_text(), revised)
        approved = self.lock.read_text()
        self.assertNotEqual(original, approved)
        for terms in ["Unlicensed", self.apache]:
            license_file.write_text(terms)
            self.run_sync()
            self.assertEqual(self.lock.read_text(), approved)
            self.assertEqual((self.dest / "LICENSE").read_text(), revised)
            self.assertIn("1 blocked", (self.root / "reports/sync-report.md").read_text())

    def test_unlocked_folder_and_invalid_local_override(self):
        (self.src / "LICENSE").write_text(self.mit)
        self.run_sync()
        self.lock.write_text(json.dumps({"demo": {"source": "local"}}))
        with self.assertRaisesRegex(ValueError, "unreviewed local"):
            check_library(self.root)
        (self.dest.parent / "unchecked").mkdir()
        with self.assertRaisesRegex(ValueError, "disagree"):
            check_library(self.root)

    def test_index_exception_does_not_reach_sync_library_or_release(self):
        (self.repo / "LICENSE").write_text(self.mit)
        self.run_sync()
        before = (self.dest / "SKILL.md").read_bytes()
        changed = before.replace(b"name:", b"license: BSD-3-Clause\nname:")
        (self.src / "SKILL.md").write_bytes(changed)
        self.run_sync("def")
        self.assertEqual((self.dest / "SKILL.md").read_bytes(), before)
        self.assertIn("license conflicts with MIT", (self.root / "reports/sync-report.md").read_text())
        (self.dest / "SKILL.md").write_bytes(changed)
        with self.assertRaisesRegex(ValueError, "license conflicts with MIT"):
            check_library(self.root)
        scripts = self.root / "scripts"
        scripts.mkdir()
        for name in ("common.py", "build_release.py"):
            shutil.copy(ROOT / "scripts" / name, scripts)
        result = subprocess.run([sys.executable, str(scripts / "build_release.py"), "--check"],
                                capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("license conflicts with MIT", result.stderr)

    def test_build_rejects_drift_before_writing(self):
        (self.repo / "LICENSE").write_text(self.mit)
        self.run_sync()
        scripts = self.root / "scripts"
        scripts.mkdir()
        for f in ("common.py", "build_release.py"):
            shutil.copy(ROOT / "scripts" / f, scripts)
        cmd = [sys.executable, str(scripts / "build_release.py")]
        subprocess.run(cmd, check=True, capture_output=True)
        package = self.root / "dist/demo.skill"
        before = package.read_bytes()
        with zipfile.ZipFile(package) as z:
            self.assertEqual(z.read("demo/LICENSE"), (self.repo / "LICENSE").read_bytes())
        (self.dest / "LICENSE").write_text(self.mit.replace("2026", "2025"))
        result = subprocess.run(cmd, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("differs from skills.lock.json", result.stderr)
        self.assertEqual(package.read_bytes(), before)
