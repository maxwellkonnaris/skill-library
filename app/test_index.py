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
        raw = json.dumps({"summary": {"generated": "2026-12-22"}, "skills": []}).encode()
        pin = {"tag": "catalog-20261222-1", "sha256": hashlib.sha256(raw).hexdigest()}
        self.fetch.return_value = io.BytesIO(raw)
        with patch.object(assemble, "read", return_value=json.dumps(pin)):
            full = assemble.build_index()
            self.assertFalse(full["sample"])
            self.assertEqual(full, assemble.build_index())
            self.fetch.assert_called_once()
            (self.out / (pin["tag"] + ".json")).write_bytes(b"invalid")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                assemble.build_index()

    def test_mismatched_download_is_never_embedded(self):
        self.fetch.return_value = io.BytesIO(b"{}")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            assemble.build_index()
        self.assertFalse(list(self.out.iterdir()))
