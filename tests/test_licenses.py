import json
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

    def run_sync(self):
        with patch.multiple(sync, ROOT=str(self.root), LOCK=str(self.lock), SKILLS=str(self.dest.parent)), \
                patch.object(sync, "fetch_repo", return_value=(str(self.repo), "abc", "2026-01-01")):
            sync.main()

    def test_full_terms(self):
        self.assertEqual(license_name(self.mit), "MIT")
        self.assertEqual(license_name(self.apache), "Apache-2.0")
        for text in ["MIT License", "CC BY-NC 4.0", self.mit + "Noncommercial only", self.apache[:2000]]:
            with self.subTest(text=text[:15]), self.assertRaises(ValueError):
                license_name(text)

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
