import re
import unittest
from pathlib import Path
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parents[1]


class ReadmeTests(unittest.TestCase):
    def test_readme_under_80_lines(self):
        self.assertLess(len((ROOT / "README.md").read_text(encoding="utf8").splitlines()), 80)

    def test_relative_document_and_image_links(self):
        for page in [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]:
            text = page.read_text(encoding="utf8")
            links = re.findall(r"\]\(\s*(<[^>]+>|[^\s)]+)", text)
            links += re.findall(r"(?m)^ {0,3}\[[^]]+\]:\s*(<[^>]+>|\S+)", text)
            for link in links:
                target = urlsplit(link.strip("<>"))
                if target.scheme or target.netloc or not target.path:
                    continue
                with self.subTest(page=page.name, link=link):
                    path = (page.parent / unquote(target.path)).resolve()
                    self.assertTrue(path.is_relative_to(ROOT) and path.is_file(), path)
