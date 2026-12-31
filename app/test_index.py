import base64
import gzip
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import assemble
import package_desktop


class IndexTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name)
        self.enterContext(patch.object(assemble, "OUT", self.out))
        self.enterContext(patch.dict(os.environ, SKILL_FINDER_INDEX="auto"))
        self.fetch = self.enterContext(patch.object(assemble.urllib.request, "urlopen"))

    def test_offline_fallback_is_labelled(self):
        self.fetch.side_effect = OSError("offline")
        index = assemble.build_index()
        self.assertTrue(index["sample"])
        sample = json.loads(gzip.decompress(base64.b64decode(index["gzip"])))
        self.assertEqual(index["date"], sample["date"])
        self.assertTrue(sample["rows"])
        with patch.dict(os.environ, SKILL_FINDER_INDEX="full"), self.assertRaises(OSError):
            assemble.build_index()

    def test_verify_before_caching_and_on_reuse(self):
        raw = gzip.compress(json.dumps({"date": "2026-12-22", "rows": [{"name": "demo"}]}).encode())
        pin = {"tag": "catalog-20261222-1", "sha256": hashlib.sha256(raw).hexdigest()}
        self.fetch.return_value = io.BytesIO(raw)
        with patch.object(assemble, "read", return_value=json.dumps(pin)):
            full = assemble.build_index()
            self.assertFalse(full["sample"])
            self.assertEqual(full, assemble.build_index())
            self.fetch.assert_called_once()
            self.assertTrue(self.fetch.call_args.args[0].endswith("/app-index.json.gz"))
            self.assertEqual(base64.b64decode(full["gzip"]), raw)
            (self.out / (pin["tag"] + ".app-index.json.gz")).write_bytes(b"invalid")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                assemble.build_index()

    def test_oversized_download_is_rejected_before_caching(self):
        self.fetch.return_value = io.BytesIO(b"12345")
        with patch.object(assemble, "MAX_CATALOG_BYTES", 4), self.assertRaisesRegex(ValueError, "size limit"):
            assemble.build_index(require_full=True)
        self.assertFalse(list(self.out.iterdir()))

    def test_unpacked_and_cache_limits(self):
        raw = gzip.compress(b"x" * 5000)
        pin = {"tag": "catalog-20261222-1", "sha256": hashlib.sha256(raw).hexdigest()}
        self.fetch.return_value = io.BytesIO(raw)
        with patch.object(assemble, "read", return_value=json.dumps(pin)):
            with patch.object(assemble, "MAX_UNPACKED_BYTES", 4999), self.assertRaisesRegex(ValueError, "unpacked"):
                assemble.build_index()
            self.assertFalse(list(self.out.iterdir()))
            (self.out / (pin["tag"] + ".app-index.json.gz")).write_bytes(raw)
            with patch.object(assemble, "MAX_CATALOG_BYTES", len(raw)-1), self.assertRaisesRegex(ValueError, "size limit"):
                assemble.build_index()

    def test_mismatched_download_is_never_embedded(self):
        self.fetch.return_value = io.BytesIO(b"{}")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            assemble.build_index()
        self.assertFalse(list(self.out.iterdir()))

    def test_release_build_never_falls_back(self):
        self.fetch.side_effect = OSError("offline")
        with self.assertRaises(OSError):
            assemble.build_index(require_full=True)
        with patch.dict(os.environ, SKILL_FINDER_INDEX="sample"), self.assertRaisesRegex(ValueError, "full index"):
            assemble.build_index(require_full=True)

    def test_packager_checks_embedded_index_before_creating_artifacts(self):
        dest = self.out / "artifacts"
        with patch.dict(os.environ, SKILL_FINDER_INDEX="sample"):
            sample = assemble.build_index()
        html = self.out / "Skill-Finder.html"
        html.write_text('<script type="application/json" id="catalog">' +
                        json.dumps({"index": sample}) + "</script>", encoding="utf-8")
        with (
            patch.object(sys, "argv", ["package_desktop.py", str(dest)]),
            patch.object(package_desktop.subprocess, "run") as build,
            self.assertRaisesRegex(ValueError, "full index"),
        ):
            package_desktop.main()
        build.assert_not_called()
        self.fetch.assert_not_called()
        self.assertFalse(dest.exists())

    def test_packager_rejects_a_relabelled_sample(self):
        with patch.dict(os.environ, SKILL_FINDER_INDEX="sample"):
            index = assemble.build_index()
        index["sample"] = False
        with (
            patch.object(assemble, "read", return_value='<script type="application/json" id="catalog">' +
                         json.dumps({"index": index}) + "</script>"),
            patch.object(assemble, "build_index", return_value={**index, "gzip": "different"}),
            self.assertRaisesRegex(ValueError, "differs"),
        ):
            assemble.verify_release_html()
