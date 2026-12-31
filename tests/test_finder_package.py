"""Exercise the actual release archives and CLI with a tiny offline GitHub fixture."""

import gzip
import hashlib
import importlib.metadata
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = os.environ.get("FINDER_PYTHON", sys.executable)
SHARED = {
    "ranking.py": "scripts/ranking.py",
    "search_terms.json": "scripts/search_terms.json",
    "index-source.json": "app/index-source.json",
    "lib/common.py": "scripts/common.py",
    "lib/indexed.py": "app/indexed.py",
    "lib/manager.py": "app/manager.py",
}
KEY = "example/tools/skills/demo/SKILL.md"
SKILL = b"---\nname: demo\ndescription: A test\nlicense: BSD-3-Clause\nallowed-tools: Bash\n---\n!\x60echo example\x60\n"
REV = "a" * 40
ROW = dict(
    name="demo",
    repo="example/tools",
    path="skills/demo/SKILL.md",
    revision=REV,
    description="ocean\u200bography\u0001 study",
    license="MIT",
    header_license="BSD-3-Clause",
    pushed="2026-01-01",
    scripts=["run.py"],
)

# Start the package under the target interpreter, with no site-packages. Intercept
# only the network and Git boundaries so the real checker must validate each byte.
OFFLINE = r"""
import hashlib, io, json, os, runpy, socket, subprocess, sys, urllib.request
from pathlib import Path
from urllib.parse import unquote
def deny(*args, **kwargs):
    raise AssertionError("unexpected network access")
socket.socket.connect = deny
script = Path(sys.argv.pop(1)).resolve()
sys.path.insert(0, str(script.parent))
mode = os.environ['TEST_MODE']
base = Path(os.environ['HOME']).parent
files = {p:(base/p).read_bytes() for p in ('LICENSE','skills/demo/SKILL.md','skills/demo/run.py')}
def item(p, data):
    sha = hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()
    return dict(path=p, type='blob', mode='100644', size=len(data), sha=sha)
tree = [item(p,b) for p,b in files.items()]
rev = 'a'*40
def get(url, timeout):
    if not isinstance(url, str): url = url.full_url
    if mode == 'offline': raise OSError('offline')
    if url == 'https://raw.githubusercontent.com/maxwellkonnaris/skill-library/main/app/index-source.json':
        with (base/'requests.txt').open('a') as log: log.write('latest\n')
        return io.BytesIO((base/'latest.json').read_bytes())
    if url.endswith('/app-index.json.gz'):
        return io.BytesIO((base/'test.gz').read_bytes() if mode=='refresh' else b'wrong')
    if url.startswith('https://api.github.com/repos/example/tools/git/'):
        if mode.startswith('git'): raise OSError('rate limit')
        if url.endswith('/commits/'+rev): data = dict(sha=rev, tree=dict(sha='b'*40))
        elif url.endswith('/trees/'+'b'*40+'?recursive=1'): data = dict(sha='b'*40,truncated=False,tree=tree)
        else: raise AssertionError(url)
        return io.BytesIO(json.dumps(data).encode())
    prefix='https://raw.githubusercontent.com/example/tools/'+rev+'/'
    assert url.startswith(prefix),url
    path=unquote(url[len(prefix):])
    return io.BytesIO(b'changed' if mode=='git-bad' and path.endswith('run.py') else files[path])
class Opener:
    open = staticmethod(get)
def git(cmd, **kw):
    assert mode.startswith('git') and cmd[0]=='git'
    assert kw['env']['GIT_ALLOW_PROTOCOL']=='https' and kw['env']['GIT_TERMINAL_PROMPT']=='0'
    if 'init' in cmd: out=b''
    elif 'fetch' in cmd:
        assert cmd[-1]==rev and cmd[-2]=='https://github.com/example/tools'
        out=b''
    elif 'rev-parse' in cmd: out=b'b'*40
    elif 'ls-tree' in cmd: out=b''.join(('100644 blob '+i['sha']+'\t'+i['path']+'\0').encode() for i in tree)
    else: raise AssertionError(cmd)
    return subprocess.CompletedProcess(cmd,0,out)
subprocess.run=git
urllib.request.urlopen=get
urllib.request.build_opener=lambda *args: Opener()
runpy.run_path(str(script),run_name='__main__')
"""


class FinderPackage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = root = Path(tmp.name)
        cls.dist = root / "dist"
        for path in [
            *SHARED.values(),
            "scripts/build_release.py",
            "scripts/bundles.py",
            "app/descriptions.json",
            "LICENSE",
            "CATALOG.md",
        ]:
            (root / path).parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(ROOT / path, root / path)
        shutil.copytree(ROOT / "skills/skill-finder", root / "skills/skill-finder")
        (root / "skills.lock.json").write_text(json.dumps({"skill-finder": {"source": "local"}}))
        catalog = (root / "skills/skill-finder/references/catalog.md").read_text(encoding="utf-8")
        repo, commit = re.search(
            r"^.*grill-me.*?https://github.com/([^/]+/[^/]+)/tree/([a-f0-9]{40})/", catalog, re.M
        ).groups()
        cls.repo, cls.commit = repo, commit
        rows = [
            ROW,
            dict(ROW, name="grill-me", description="grill me", repo="other/fork"),
            dict(ROW, name="grill-me", repo=repo, path="old/SKILL.md", description="grill me"),
            dict(ROW, name="grill-me-extra", path="extra/SKILL.md", description="grill me"),
            dict(ROW, name="grill-me", repo=repo, path="new/SKILL.md", revision=commit, description=""),
            dict(ROW, name="old", path="old/SKILL.md", license_review=True),
        ]
        cls.raw = gzip.compress(json.dumps(dict(rows=rows, date="2026-01-01")).encode())
        cls.sha = hashlib.sha256(cls.raw).hexdigest()
        (root / "app/index-source.json").write_text(json.dumps(dict(sha256=cls.sha, tag="catalog-20260101-1-1")))
        (root / "test.gz").write_bytes(cls.raw)
        cls.build = [sys.executable, str(root / "scripts/build_release.py"), "--index", str(root / "test.gz")]
        subprocess.run(cls.build, check=True)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.home = self.base / "home"
        self.home.mkdir()
        self.env = dict(
            os.environ,
            HOME=str(self.home),
            USERPROFILE=str(self.home),
            XDG_CACHE_HOME=str(self.base / "cache"),
            PYTHONPATH="",
            PYTHONUTF8="1",
        )
        self.skill = self.base / "skill-finder"
        self.target = self.home / ".agents/skills/demo"
        self.source = self.base / "skills/demo/SKILL.md"
        self.source.parent.mkdir(parents=True)
        self.source.write_bytes(SKILL)
        self.source.with_name("run.py").write_bytes(b"raise AssertionError('do not run')")
        (self.base / "LICENSE").write_bytes((ROOT / "LICENSE").read_bytes())
        (self.base / "test.gz").write_bytes(self.raw)
        self.publish("catalog-20260101-1-1", self.sha)
        with zipfile.ZipFile(self.dist / "skill-finder.zip") as z:
            z.extractall(self.base)

    def publish(self, tag, sha):
        (self.base / "latest.json").write_text(json.dumps(dict(tag=tag, sha256=sha)))

    def cli(self, *args, mode="normal", error=None, direct=False, folder=None):
        program = "find_skills.py" if args[0] in ("search", "show") else "install_skill.py"
        cmd = [RUNTIME, "-S"] + ([] if direct else ["-c", OFFLINE])
        env = dict(self.env, TEST_MODE=mode)
        if direct:  # Without the fake network, block the real one.
            env.update(dict.fromkeys(("HTTPS_PROXY", "https_proxy"), "http://127.0.0.1:9"), NO_PROXY="", no_proxy="")
        result = subprocess.run(
            [*cmd, "scripts/" + program, *args],
            cwd=folder or self.skill,
            env=env,
            capture_output=True,
            encoding="utf-8",
            timeout=45,
        )
        self.assertNotIn("Traceback", result.stderr)
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_archive_contents_and_bare_interpreter(self):
        self.assertEqual(
            (self.dist / "skill-finder.zip").read_bytes(), (self.dist / "skill-finder.skill").read_bytes()
        )
        self.assertEqual(self.cli("search", "demo", direct=True)["skills_searched"], 6)
        self.assertEqual(self.cli("search", "demo", mode="offline")["index_date"], "2026-01-01")
        with zipfile.ZipFile(self.dist / "all-skills.zip") as z:
            self.assertNotIn("skill-finder/scripts/app-index.json.gz", z.namelist())
            for target, original in SHARED.items():
                expected = (self.root / original).read_bytes()
                self.assertEqual(z.read("skill-finder/scripts/" + target), expected)
                self.assertEqual((self.skill / "scripts" / target).read_bytes(), expected)
            dist = importlib.metadata.distribution("PyYAML")
            self.assertEqual(dist.version, "6.0.5")
            for f in dist.files:
                if str(f).startswith("yaml/") and f.suffix == ".py":
                    self.assertEqual(z.read("skill-finder/scripts/lib/" + str(f)), f.locate().read_bytes())
            self.assertTrue(z.read("skill-finder/scripts/lib/yaml/LICENSE"))

    def test_incomplete_checkout(self):
        for verb in ("search", "check"):
            self.cli(verb, "demo", folder=self.root / "skills/skill-finder", error="incomplete", direct=True)
        partial = self.base / "partial"
        (partial / "scripts").mkdir(parents=True)
        for filename in ("find_skills.py", "install_skill.py", "ranking.py"):
            shutil.copyfile(self.skill / "scripts" / filename, partial / "scripts" / filename)
        for verb in ("search", "check"):
            self.cli(verb, "demo", folder=partial, error="incomplete", direct=True)

    def test_unapproved_files_and_bad_build_pin(self):
        bad = self.base / "wrong.gz"
        bad.write_bytes(b"wrong")
        result = subprocess.run([*self.build[:-1], str(bad)], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("checksum", result.stderr)
        clone = self.base / "local"
        shutil.copytree(self.root / "skills", clone / "skills")
        for source in [
            "LICENSE",
            "skills.lock.json",
            "scripts/bundles.py",
            "scripts/common.py",
            "app/descriptions.json",
        ]:
            (clone / source).parent.mkdir(exist_ok=True)
            shutil.copyfile(self.root / source, clone / source)
        cmd = [sys.executable, "-c", "import bundles; bundles.library()"]
        subprocess.run(cmd, cwd=clone / "scripts", check=True)
        (clone / "skills/skill-finder/scripts/other.py").write_text("extra")
        result = subprocess.run(cmd, cwd=clone / "scripts", capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("additional files", result.stderr)

    def test_queries(self):
        for args in [("",), ("!?...",), ("the and for",), ("demo", "  ")]:
            self.cli("search", *args, error="meaningful word")
        for args in [("q",) * 7, ("q" * 201,)]:
            self.cli("search", *args, error="at most 6")
        self.cli("show", "missing", error="No indexed skill")
        self.cli("check", "missing", error="No indexed skill")

    def test_metadata_and_hidden_characters(self):
        data = self.cli("search", "demo", "study xqq yyy zzz")
        row = data["results"]["demo"][0]
        self.assertEqual(row["description"], "oceanography study")
        self.assertEqual(row["id"], KEY)
        self.assertEqual(
            (row["name"], row["license"], row["label"]), ("demo", "MIT", "automatic checks only")
        )
        self.assertEqual(row["scripts"], 1)
        self.assertEqual(row["license_in_skill"], "BSD-3-Clause")
        self.assertEqual(row["repository_updated"], "2026-01-01")
        self.assertIn(REV, row["link"])
        self.assertEqual(data["results"]["study xqq yyy zzz"][0]["words_matched"], "1 of 4")
        self.source.write_bytes("a\u200bb\u202ec\U000e0020d".encode())
        shown = self.cli("show", KEY)
        self.assertEqual(shown["skill_text"], "abcd")
        self.assertEqual(shown["hidden_characters_removed"], 3)
        self.assertEqual(shown["script_files"], ["run.py"])
        self.assertFalse(shown["text_cut_short"])
        self.assertIn("warning", self.cli("search", "old")["results"]["old"][0])

    def test_reviewed_copy_beyond_cutoff(self):
        hits = self.cli("search", "grill me", "--limit", "1")["results"]["grill me"]
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["label"], "reviewed")
        self.assertEqual(hits[0]["others_with_this_name"], 2)
        self.assertIn(self.commit, hits[0]["link"])
        old = self.cli("search", "grill-me", "--limit", "1")["results"]["grill-me"][0]
        self.assertEqual(old["label"], "reviewed")
        data = json.loads(gzip.decompress(self.raw))
        data["rows"] = [data["rows"][2]]
        raw = gzip.compress(json.dumps(data).encode())
        (self.skill / "scripts/app-index.json.gz").write_bytes(raw)
        (self.skill / "scripts/index-source.json").write_text(
            json.dumps(dict(sha256=hashlib.sha256(raw).hexdigest(), tag="catalog-20260101-1-1"))
        )
        other = self.cli("search", "grill-me")["results"]["grill-me"][0]
        self.assertEqual(other["label"], "reviewed at another version")
        self.assertIn(self.commit, other["reviewed_link"])

    def test_cache_and_connection_failure(self):
        combined = self.base / "combined"
        with zipfile.ZipFile(self.dist / "all-skills.zip") as z:
            z.extractall(combined)
        folder = combined / "skill-finder"
        self.cli("search", "demo", folder=folder, mode="offline", error="references/catalog.md")
        self.cli("search", "demo", folder=folder, error="pinned checksum")
        cache = self.base / "cache/skill-finder" / (self.sha + ".json.gz")
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(b"broken")
        self.cli("search", "demo", folder=folder, mode="refresh")
        self.assertEqual(cache.read_bytes(), self.raw)
        self.cli("search", "demo", folder=folder, mode="offline")
        self.cli("show", KEY, mode="offline", error="offline")

    def test_newer_index(self):
        def search(mode="refresh"):
            result = self.cli("search", "demo", mode=mode)
            return result["index_date"], result["index_status"].split(".")[0]

        newest, unchecked = "This is the newest list", "Could not check for a newer list"
        unusable = "A newer list exists but could not be used"
        latest = self.base / "cache/skill-finder/latest.json"
        self.assertEqual(search(), ("2026-01-01", newest))
        data = json.loads(gzip.decompress(self.raw))

        def release(tag, **changes):
            raw = gzip.compress(json.dumps(dict(data, **changes)).encode())
            (self.base / "test.gz").write_bytes(raw)
            self.publish(tag, hashlib.sha256(raw).hexdigest())
            latest.unlink()

        # Used when newer, remembered offline, and requested once a day.
        release("catalog-20260201-2-1", date="2026-02-01")
        (self.base / "requests.txt").unlink()
        self.assertEqual(search(), ("2026-02-01", newest))
        self.assertEqual(search(), ("2026-02-01", newest))
        self.assertEqual((self.base / "requests.txt").read_text(), "latest\n")
        os.utime(latest, (1, 1))
        self.assertEqual(search("offline"), ("2026-02-01", unchecked))
        self.assertEqual(search(), ("2026-02-01", newest))
        # An older list, a wrong checksum, an unknown format and a bad file all keep the bundled list.
        release("catalog-20250101-9-9", date="2025-01-01")
        self.assertEqual(search(), ("2026-01-01", newest))
        for changes in (dict(rows=[]), dict(rows=[{"title": "x"}])):
            release("catalog-20260301-3-1", date="2026-03-01", **changes)
            self.assertEqual(search(), ("2026-01-01", unusable))
        release("catalog-20260401-4-1", date="2026-04-01")
        self.publish("catalog-20260401-4-1", "0" * 64)
        self.assertEqual(search(), ("2026-01-01", unusable))
        for bad in ("<html>", "[]", "null", "{}", " " * 20_000):
            latest.unlink(missing_ok=True)
            (self.base / "latest.json").write_text(bad)
            self.assertEqual(search(), ("2026-01-01", unchecked))
        self.publish("../../evil", "../../evil")
        self.assertEqual(search(), ("2026-01-01", newest))

    def install_args(self, code):
        return ("install", KEY, "--for", "codex", "--confirm", code, "--accept-license", "--accept-commands")

    def test_check_and_confirmations(self):
        report = self.cli("check", KEY)
        self.assertEqual(list(self.home.iterdir()), [])
        self.assertEqual(report["scripts"], ["run.py"])
        self.assertEqual(report["files"], 3)
        self.assertTrue(report["needs_accept_commands"] and report["needs_accept_license"])
        self.assertIn("echo example", str(report["automatic_commands"]))
        args = self.install_args(report["confirm"])
        self.cli(*self.install_args("wrong"), error="does not match")
        self.cli(*args[:-2], "--accept-commands", error="license difference")
        self.cli(*args[:-1], error="automatic commands")
        self.assertFalse(self.target.exists())
        self.source.write_bytes(SKILL + b"changed")
        self.cli(*args, error="does not match")
        self.assertFalse(self.target.exists())

    def test_install_update_and_undo(self):
        args = self.install_args(self.cli("check", KEY)["confirm"])
        self.cli(*args)
        first = self.target / "SKILL.md"
        self.assertEqual(first.read_bytes(), SKILL)
        self.assertTrue(self.cli("list", "--for", "codex")["skills"][0]["undo"])
        self.source.write_bytes(SKILL + b"new")
        self.cli(*self.install_args(self.cli("check", KEY)["confirm"]))
        self.assertEqual(first.read_bytes(), SKILL + b"new")
        self.cli("undo", "demo", "--for", "codex")
        self.assertEqual(first.read_bytes(), SKILL)
        self.cli("undo", "demo", "--for", "codex")
        self.assertFalse(self.target.exists())

    def test_refuse_collision_edit_and_invalid_undo(self):
        for name in ("unknown", "../../x"):
            self.cli("undo", name, "--for", "codex", error="did not install")
        args = self.install_args(self.cli("check", KEY)["confirm"])
        self.cli(*args)
        file = self.target / "SKILL.md"
        file.write_bytes(b"edited")
        self.cli(*args, error="locally changed")
        self.cli("undo", "demo", "--for", "codex", error="edited")
        self.assertEqual(file.read_bytes(), b"edited")
        foreign = self.home / ".cursor/skills/demo"
        foreign.mkdir(parents=True)
        (foreign / "SKILL.md").write_bytes(b"other")
        self.cli(*[a if a != "codex" else "cursor" for a in args], error="existing copy")
        self.assertEqual((foreign / "SKILL.md").read_bytes(), b"other")

    def test_package_does_not_overwrite(self):
        code = self.cli("check", KEY)["confirm"]
        args = ("package", KEY, "--output", str(self.home), "--confirm", code)
        self.cli(*args, error="licenses differ")
        self.cli(*args, "--accept-license", error="automatically")
        flags = ("--accept-license", "--accept-commands")
        result = self.cli(*args, *flags)
        file = self.home / "demo.skill"
        self.assertEqual(hashlib.sha256(file.read_bytes()).hexdigest(), result["sha256"])
        with zipfile.ZipFile(file) as z:
            self.assertEqual(z.read("demo/SKILL.md"), SKILL)
        self.cli(*args, *flags, error="Nothing was changed")
        self.assertEqual(hashlib.sha256(file.read_bytes()).hexdigest(), result["sha256"])

    def test_git_fallback_checks_fingerprints(self):
        self.assertEqual(self.cli("check", KEY, mode="git")["confirm"], self.cli("check", KEY)["confirm"])
        self.cli("check", KEY, mode="git-bad", error="Git blob SHA mismatch")
        self.assertEqual(list(self.home.iterdir()), [])
