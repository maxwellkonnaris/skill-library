import ast
import hashlib
import unittest

from distribution.npm import assemble


class NpmPackageTests(unittest.TestCase):
    def test_transitive_local_imports_are_packaged(self):
        modules = {p.stem: p for folder in ("app", "scripts")
                   for p in (assemble.ROOT / folder).glob("*.py")}
        pending = ["desktop"]
        visited = set()
        while pending:
            name = pending.pop()
            if name in visited or name not in modules:
                continue
            visited.add(name)
            path = modules[name]
            self.assertIn(path.relative_to(assemble.ROOT).as_posix(), assemble.BACKEND)
            for node in ast.walk(ast.parse(path.read_bytes())):
                if isinstance(node, ast.Import):
                    pending.extend(alias.name.split(".")[0] for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    pending.append(node.module.split(".")[0])

    def test_rejects_different_html_or_commit(self):
        html = b"test input"
        with self.assertRaisesRegex(ValueError, "checksum"):
            assemble.verify_inputs(html, "0" * 64, "0" * 40)
        with self.assertRaisesRegex(ValueError, "commit"):
            assemble.verify_inputs(html, hashlib.sha256(html).hexdigest(), "0" * 40)
