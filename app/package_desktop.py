"""Build native artifacts on each OS. A new output directory prevents accidental replacement."""

import argparse
import hashlib
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from assemble import verify_release_html

APP = Path(__file__).resolve().parent
ROOT = APP.parent
RUNTIME = "617aa77314d57c8b8e4fae9c3f0b35af7b30d5529cb69e98f64f92510ed98a46"


def appimage(runtime, binary, out, tmp):
    if hashlib.sha256(runtime.read_bytes()).hexdigest() != RUNTIME:
        raise ValueError(
            "AppImage runtime differs from the reviewed x86_64 runtime. Check the upstream release before updating the digest."
        )
    root = tmp / "SkillFinder.AppDir"
    root.mkdir()
    shutil.copy2(binary, root / "AppRun")
    (root / "skill-finder.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=Skill Finder\nExec=AppRun\nIcon=skill-finder\nCategories=Utility;\nTerminal=false\n"
    )
    (root / "skill-finder.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><rect width="100" height="100" rx="26" fill="#195e4c"/><circle cx="50" cy="50" r="34" fill="none" stroke="white" stroke-width="5"/><path d="M70 30L57 57 30 70 43 43Z" fill="white"/></svg>'
    )
    image = out / "Skill-Finder-Linux-x86_64.AppImage"
    offset = runtime.stat().st_size
    subprocess.run(
        [
            "mksquashfs",
            root,
            image,
            "-noappend",
            "-comp",
            "gzip",
            "-processors",
            "2",
            "-offset",
            str(offset),
        ],
        check=True,
    )
    with image.open("r+b") as stream:
        stream.write(runtime.read_bytes())
    image.chmod(0o755)
    subprocess.run([image, "--appimage-extract-and-run", "--smoke-test"], check=True)


def test_binary(binary, browser):
    subprocess.run([binary, "--smoke-test"], check=True, timeout=90)
    if browser:
        subprocess.run(
            ["node", "browser.test.mjs"],
            cwd=APP,
            check=True,
            timeout=300,
            env={**os.environ, "BINARY": str(binary)},
        )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("destination", type=Path)
    ap.add_argument("--runtime", type=Path)
    ap.add_argument("--browser-test", action="store_true")
    args = ap.parse_args()
    verify_release_html()
    out = args.destination.resolve()
    out.mkdir(parents=True, exist_ok=False)
    mac = sys.platform == "darwin"
    windows = sys.platform == "win32"
    name = "SkillFinder"
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        cmd = [
            sys.executable,
            "-m",
            "PyInstaller",
            "--name",
            name,
            "--paths",
            str(ROOT / "scripts"),
            "--distpath",
            str(root / "dist"),
            "--workpath",
            str(root / "obj"),
            "--specpath",
            str(root),
        ]
        cmd += ["--onedir" if mac else "--onefile"]
        if mac or windows:
            cmd += ["--windowed"]
        if mac:
            cmd += ["--osx-bundle-identifier", "com.maxwellkonnaris.skillfinder"]
            if os.environ.get("FINDER_SIGN_ID"):
                cmd += ["--codesign-identity", os.environ["FINDER_SIGN_ID"]]
        for filename in ("Skill-Finder.html", "packages.json"):
            cmd += ["--add-data", str(APP / "build" / filename) + ":build"]
        subprocess.run([*cmd, str(APP / "desktop.py")], check=True)
        if mac:
            bundle = root / "dist" / "SkillFinder.app"
            test_binary(bundle / "Contents/MacOS/SkillFinder", args.browser_test)
            staging = root / "image"
            staging.mkdir()
            bundle.rename(staging / bundle.name)
            (staging / "Applications").symlink_to(
                "/Applications", target_is_directory=True
            )
            subprocess.run(
                [
                    "hdiutil",
                    "create",
                    "-volname",
                    "Skill Finder",
                    "-srcfolder",
                    staging,
                    "-format",
                    "UDZO",
                    out / f"Skill-Finder-macOS-{platform.machine()}.dmg",
                ],
                check=True,
            )
        else:
            binary = root / "dist" / ("SkillFinder.exe" if windows else name)
            test_binary(binary, args.browser_test)
            shutil.copy2(
                binary,
                out
                / (
                    "Skill-Finder-Windows-x64.exe"
                    if windows
                    else f"Skill-Finder-Linux-{platform.machine()}"
                ),
            )
            if args.runtime and platform.machine() == "x86_64" and not windows:
                appimage(args.runtime, binary, out, root)
    if not mac and not windows:
        shutil.copy2(
            APP / "build" / "Skill-Finder.html", out / "Skill-Finder-Offline.html"
        )
    print("Native build and isolated smoke test passed.")


if __name__ == "__main__":
    main()
