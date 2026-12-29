"""Build portable, license-checked collections and manage project-local activation."""

import argparse
import base64
import hashlib
import json
import os
import re
import stat
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TARGETS = {"codex": ".agents", "claude": ".claude", "cursor": ".cursor"}
FORMAT = "skill-finder/v1"
TRUSTED = {}


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch("[a-z0-9][a-z0-9-]{0,63}", value):
        raise ValueError("Use a lowercase identifier with letters, digits and hyphens")
    return value


def safe_path(name):
    if not isinstance(name, str) or any(
        p in ("", ".", "..") or p.endswith((" ", ".")) or re.search(r"[\\:\x00-\x1f]", p)
        for p in name.split("/")
    ):
        raise ValueError("Invalid file path")
    return name


def plain(p):
    if p.is_symlink() or p.is_junction():
        raise ValueError(f"Linked path refused: {p}")
    return p


def read_tree(folder):
    files = {}

    def fail(exc):
        raise exc

    for parent, dirs, names in os.walk(plain(folder), onerror=fail):
        for item in dirs + names:
            plain(Path(parent) / item)
        for item in names:
            path = Path(parent) / item
            if not path.is_file() or path.stat().st_size > 16_000_000:
                raise ValueError(f"Unexpected file: {path}")
            files[safe_path(path.relative_to(folder).as_posix())] = path.read_bytes()
    return files


def digest(files):
    h = hashlib.sha256()
    for name, data in sorted(files.items()):
        h.update(name.encode() + b"\0" + hashlib.sha256(data).digest())
    return h.hexdigest()


def library():
    if getattr(sys, "frozen_kit", None):
        return sys.frozen_kit["items"]
    from common import check_library, check_folder, SKIP

    lock = check_library(ROOT)
    descriptions = json.loads((ROOT / "app/descriptions.json").read_text(encoding="utf8"))
    result = {}
    for key, item in lock.items():
        folder = ROOT / "skills" / identifier(key)
        check = check_folder(str(folder))
        if check["errors"] or check["meta"]["name"] != key:
            raise ValueError(f"Invalid packaged skill: {key}")
        files = {k: v for k, v in read_tree(folder).items() if not SKIP.intersection(k.split("/"))}
        if item.get("source") == "local":
            if set(files) != {"SKILL.md", "references/catalog.md"}:
                raise ValueError("Review additional files in the local skill before bundling")
            files["LICENSE"] = (ROOT / "LICENSE").read_bytes()
        result[key] = dict(
            name=key,
            sha256=digest(files),
            license=item.get("license", "MIT"),
            repo=item.get("repo", "maxwellkonnaris/skill-library"),
            revision=item.get("commit"),
            path=item.get("path", "skills/" + key),
            description=descriptions[key]["desc"],
            requires=str(check["meta"].get("compatibility", "")),
            warnings=check["warnings"],
            files={k: base64.b64encode(v).decode() for k, v in files.items()},
        )
    return result


def kit():
    if getattr(sys, "frozen_kit", None):
        return sys.frozen_kit
    items = library()
    hashes = {k: v["sha256"] for k, v in items.items()}
    script = Path(__file__).read_text(encoding="utf8").replace("TRUSTED = {}", "TRUSTED = " + repr(hashes), 1)
    return dict(
        items=items,
        atlas=json.loads((HERE / "atlas.json").read_text(encoding="utf8")),
        runtime=script,
        activation={target: activation(target) for target in TARGETS},
        license=(ROOT / "LICENSE").read_text(encoding="utf8"),
    )


def portable(out, data, profiles=(), papers=()):
    """A dependency-free CLI built from the same checked files as the offline catalog."""
    with zipfile.ZipFile(out, "x", zipfile.ZIP_DEFLATED) as archive:
        archive.write(HERE / "research.py", "research.py")
        archive.writestr("workflows.json", json.dumps(profiles))
        archive.writestr("papers.json", json.dumps(papers))
        archive.writestr("library.json", json.dumps(data))
        archive.writestr("LICENSE", data["license"])
        archive.writestr(
            "__main__.py",
            'import sys,zipfile,json\nwith zipfile.ZipFile(sys.argv[0]) as z:\n    sys.frozen_kit=json.loads(z.read("library.json"))\n'
            + Path(__file__).read_text(encoding="utf8"),
        )


def plan(data, preset=None, skills=(), name=None):
    if preset and preset not in data["atlas"]:
        raise ValueError("Unknown workflow. Use list to see presets.")
    spec = data["atlas"].get(preset, {})
    steps = list(spec.get("steps", []))
    for key in skills:
        if key not in data["items"]:
            raise ValueError(f"Not in the checked library: {key}")
        if not any(s["skill"] == key for s in steps):
            steps.append(dict(skill=key, role=key, output=data["items"][key]["description"]))
    if not steps:
        raise ValueError("Choose a preset or at least one --skill")
    return dict(
        format=FORMAT,
        id=identifier(name or preset or "custom"),
        preset=preset,
        workflow={**spec, "steps": steps},
        skills=[{k: v for k, v in data["items"][s["skill"]].items() if k != "files"} for s in steps],
        references=[],
        tested=False,
    )


def check(manifest, trusted):
    if manifest["format"] != FORMAT or not isinstance(manifest["skills"], list) or not manifest["skills"]:
        raise ValueError("Expected a nonempty Skill Finder v1 bundle")
    identifier(manifest["id"])
    hashes = {}
    for item in manifest["skills"]:
        name = identifier(item["name"])
        if name in hashes or name not in trusted or item["sha256"] != trusted[name]:
            raise ValueError(f"Unknown, duplicate or changed skill: {name}")
        hashes[name] = item["sha256"]
    if list(hashes) != [s["skill"] for s in manifest["workflow"]["steps"]]:
        raise ValueError("Skill list differs from workflow steps")
    return hashes


def activation(target):
    if target not in TARGETS:
        raise ValueError("Unknown project target")
    commands = ["    python bundle.py inspect"] + [
        f"    python bundle.py {action} --project /path/to/project --target {target}"
        for action in ("on", "status", "off")
    ]
    return "\n\n".join(
        [
            "## Project activation",
            "Extract the archive. Read bundle.json, the skill folders and bundle.py. Use Python 3.12+. Run python bundle.py to open the optional Tk project picker or use the commands below.",
            "\n".join(commands),
            "Targets are codex, claude and cursor. Restart or reload the assistant. Give it this file as the project plan. References are for review only. Activation copies files and does not install dependencies or run steps.",
        ]
    )


def guide(m):
    wf = m["workflow"]
    lines = [
        "# " + m["id"],
        wf.get("goal") or "Custom project collection.",
        "Proposed workflow. Review the files and prerequisites before use.",
        "## Steps",
    ]
    lines.extend(f"{i}. {s['role']} ({s['skill']}) — {s['output']}" for i, s in enumerate(wf["steps"], 1))
    lines.extend([wf.get("checkpoint", ""), wf.get("limitation", ""), "## Requirements"])
    lines.extend(
        "- " + i["name"] + " — " + (i["requires"] or "Inspect SKILL.md for requirements.")
        for i in m["skills"]
    )
    lines.append(activation(m.get("target", "codex")))
    return "\n\n".join(filter(None, lines)) + "\n"


def pack(data, m, out):
    hashes = check(m, {k: v["sha256"] for k, v in data["items"].items()})
    with zipfile.ZipFile(out, "x", zipfile.ZIP_DEFLATED) as z:
        z.writestr("bundle.json", json.dumps(m, indent=2, ensure_ascii=False))
        z.writestr("WORKFLOW.md", guide(m))
        z.writestr("bundle.py", data["runtime"])
        z.writestr("LICENSE", data["license"])
        for name in hashes:
            for key, encoded in data["items"][name]["files"].items():
                z.writestr("skills/" + name + "/" + safe_path(key), base64.b64decode(encoded))


def load(path):
    trusted = TRUSTED or {k: v["sha256"] for k, v in library().items()}
    if path.is_dir():
        m = json.loads(plain(path / "bundle.json").read_text(encoding="utf8"))
        names = check(m, trusted)
        workflow = plain(path / "WORKFLOW.md")
        expected = guide(m).encode()
        if not workflow.is_file() or workflow.stat().st_size != len(expected) or workflow.read_bytes() != expected:
            raise ValueError("Missing or changed WORKFLOW.md")
        files = {k: read_tree(plain(path / "skills") / k) for k in names}
    elif path.suffix == ".json" and not TRUSTED:
        m = json.loads(path.read_text(encoding="utf8"))
        names = check(m, trusted)
        items = library()
        files = {k: {p: base64.b64decode(v) for p, v in items[k]["files"].items()} for k in names}
    else:
        with zipfile.ZipFile(path) as z:
            infos = z.infolist()
            if (
                len(infos) > 4000
                or sum(i.file_size for i in infos) > 32_000_000
                or len(set(z.namelist())) != len(infos)
            ):
                raise ValueError("Oversized or duplicate ZIP entries")
            m = json.loads(z.read("bundle.json"))
            names = check(m, trusted)
            if "WORKFLOW.md" not in z.namelist() or z.read("WORKFLOW.md") != guide(m).encode():
                raise ValueError("Missing or changed WORKFLOW.md")
            files = {k: {} for k in names}
            for entry in infos:
                key = safe_path(entry.filename)
                if stat.S_ISLNK(entry.external_attr >> 16):
                    raise ValueError("Linked archive entry")
                if key in {"bundle.json", "WORKFLOW.md", "bundle.py", "LICENSE"}:
                    continue
                prefix, name, rel = key.split("/", 2)
                if prefix != "skills" or name not in names:
                    raise ValueError("Unexpected archive entry")
                files[name][rel] = z.read(entry)
    if any(digest(files[k]) != v for k, v in names.items()):
        raise ValueError("Skill checksum mismatch")
    return m, files


def project(action, project, target, manifest=None, files=None, *, dry_run=False, bundle_id=None):
    base = Path(project).resolve(strict=True)
    if not base.is_dir() or base == Path.home().resolve() or base == base.parent:
        raise ValueError("Choose an existing project directory, not your home or filesystem root")
    folder = plain(plain(base / TARGETS[target]) / "skills")
    store = plain(base / ".skill-finder")
    state = plain(store / (target + ".json"))
    result = dict(project=str(base), target=target, folder=str(folder), action=action, dry_run=dry_run)
    if action != "status" and not dry_run:
        store.mkdir(mode=0o700, exist_ok=True)
    # An exclusive lock protects overlapping collections from concurrent changes.
    lock = None
    if action != "status" and not dry_run:
        lock = plain(store / "changes.lock").open("x")
    try:
        saved = (
            json.loads(state.read_text(encoding="utf8")) if state.exists() else {"active": {}, "plans": {}}
        )
        active, plans = saved["active"], saved["plans"]

        def combined(bundles):
            hashes = {}
            for key, record in bundles.items():
                identifier(key)
                for name, h in record.items():
                    if hashes.setdefault(identifier(name), h) != h:
                        raise ValueError(f"Version conflict for {name}")
            return hashes

        old = combined(active)
        changed = [
            k for k, h in old.items() if not (folder / k).is_dir() or digest(read_tree(folder / k)) != h
        ]
        if action == "status":
            return dict(result, active=active, changed=changed, plans=plans)
        if changed:
            raise ValueError("Local edits or missing files. Resolve before switching: " + ", ".join(changed))
        key = identifier(bundle_id or manifest["id"])
        new = dict(active)
        if action == "on":
            desired = {k: digest(v) for k, v in files.items()}
            if key in new and new[key] != desired:
                raise ValueError("Disable the existing bundle before replacing it")
            new[key] = desired
            if key in plans and plans[key] != manifest:
                raise ValueError("This bundle name has a different plan. Disable it first.")
            plans[key] = manifest
        elif action == "off":
            new.pop(key, None)
            plans.pop(key, None)
        else:
            raise ValueError("Expected on, off or status")
        merged = combined(new)
        add = sorted(merged.keys() - old.keys())
        remove = sorted(old.keys() - merged.keys())
        for name in add:
            if plain(folder / name).exists():
                raise ValueError(f"Existing unmanaged skill: {name}")
        result.update(bundle=key, active=new, added=add, disabled=remove)
        if dry_run or new == active:
            return result
        folder.mkdir(parents=True, exist_ok=True)
        moves = []
        with tempfile.TemporaryDirectory(dir=store) as temp:
            staging = Path(temp)
            for name in add:
                for rel, content in files[name].items():
                    dest = staging / name / safe_path(rel)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    with dest.open("xb") as f:
                        f.write(content)
                moves.append((staging / name, folder / name))
            if remove:
                backup = Path(tempfile.mkdtemp(prefix="disabled-", dir=store))
                result["backup"] = str(backup)
                moves.extend((folder / name, backup / name) for name in remove)
            pending = staging / "active.json"
            pending.write_text(json.dumps(dict(active=new, plans=plans), indent=2), encoding="utf8")
            done = []
            try:
                for src, dest in moves:
                    if plain(dest).exists():
                        raise ValueError(f"Destination exists: {dest}")
                    src.rename(dest)
                    done.append((src, dest))
                pending.replace(state)
            except BaseException:
                for src, dest in reversed(done):
                    dest.rename(src)
                raise
        return result
    finally:
        if lock:
            lock.close()
            (store / "changes.lock").unlink()


def picker():
    """Local UI for an extracted collection. All mutations use the CLI transaction."""
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox, ttk
    except ImportError as exc:
        raise ValueError("Tk unavailable. See WORKFLOW.md for on/off commands.") from exc
    manifest, files = load(HERE)
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        raise ValueError("No desktop display. See WORKFLOW.md for on/off commands.") from exc
    root.title("Skill Finder · Project bundles")
    frame = ttk.Frame(root, padding=22)
    frame.grid(sticky="nsew")
    location = tk.StringVar()
    target = tk.StringVar(value="codex")
    info = tk.StringVar(value="Choose an existing project to inspect its active bundles.")
    ttk.Label(frame, text=manifest["id"], font=("TkDefaultFont", 16, "bold")).grid(columnspan=3, sticky="w")
    ttk.Label(frame, text=", ".join(files), wraplength=480).grid(columnspan=3, sticky="w", pady=10)

    def update(action="status"):
        if not location.get():
            return
        try:
            args = (location.get(), target.get(), manifest, files)
            if action != "status":
                preview = project(action, *args, dry_run=True)
                changes = preview["added"] + preview["disabled"]
                text = f"Turn {action} {manifest['id']} in {preview['folder']}?\n\n" + (
                    ", ".join(changes) or "No skill folders need to move."
                )
                if not messagebox.askokcancel("Review changes", text, parent=root):
                    return
                project(action, *args)
            report = project("status", *args)
            info.set(
                "Active bundles · "
                + (", ".join(report["active"]) or "None")
                + "\n"
                + (
                    "Local changes · " + ", ".join(report["changed"])
                    if report["changed"]
                    else "Reload your assistant after switching."
                )
            )
        except (ValueError, OSError, KeyError, TypeError) as exc:
            messagebox.showerror("Project unchanged", str(exc), parent=root)

    def choose():
        path = filedialog.askdirectory(parent=root, mustexist=True)
        if path:
            location.set(path)
            update()

    ttk.Button(frame, text="Choose project…", command=choose).grid(row=2, column=0, sticky="w")
    targets = ttk.Combobox(frame, textvariable=target, values=list(TARGETS), state="readonly")
    targets.grid(row=2, column=1, columnspan=2, sticky="e")
    targets.bind("<<ComboboxSelected>>", lambda event: update())
    ttk.Label(frame, textvariable=location, wraplength=480).grid(row=3, columnspan=3, sticky="w", pady=8)
    ttk.Label(frame, textvariable=info, wraplength=480).grid(row=4, columnspan=3, sticky="w", pady=8)
    for i, action in enumerate(("on", "off", "status")):
        ttk.Button(
            frame,
            text="Refresh" if action == "status" else "Turn " + action,
            command=lambda a=action: update(a),
        ).grid(row=5, column=i, padx=4, pady=8)
    root.mainloop()
    return {"closed": True}


def run(argv=None):
    if TRUSTED and not (sys.argv[1:] if argv is None else argv):
        return picker()
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    if not TRUSTED:
        import research

        papers = sub.add_parser("papers")
        research.paper_args(papers)
        papers.add_argument("--papers", type=Path, help="Use an exported papers.json")
        sub.add_parser("list")
        if not getattr(sys, "frozen_kit", None):
            sub.add_parser("build").add_argument("--output", type=Path, required=True)
        search = sub.add_parser("search")
        search.add_argument("query")
        search.add_argument("--workflows", type=Path, help="Use a workflows.json snapshot")
        search.add_argument("--limit", type=int, default=10)
        for action in ("plan", "pack"):
            p = sub.add_parser(action)
            p.add_argument("preset", nargs="?")
            p.add_argument("--skill", action="append", default=[])
            p.add_argument("--name")
            p.add_argument("--query", help="Attach matching source references for review")
            p.add_argument("--workflows", type=Path, help="Use a workflows.json snapshot")
            if action == "pack":
                p.add_argument("--manifest", type=Path)
                p.add_argument("--output", type=Path, required=True)
    for action in ("inspect", "on", "off", "status"):
        p = sub.add_parser(action)
        if action != "status":
            p.add_argument("bundle", type=Path, nargs="?" if TRUSTED else None, default=HERE)
        if action != "inspect":
            p.add_argument("--project", required=True, type=Path)
            p.add_argument("--target", choices=TARGETS, default="codex")
        if action in ("on", "off"):
            p.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    if args.action == "papers":
        if args.papers:
            rows = json.loads(args.papers.read_text(encoding="utf8"))
        elif getattr(sys, "frozen_kit", None):
            with zipfile.ZipFile(sys.argv[0]) as archive:
                rows = json.loads(archive.read("papers.json"))
        else:
            parser.error("Supply --papers path/to/papers.json")
        return research.find_papers(
            rows, args.query, args.scope, args.limit, args.offset, args.measure, args.architecture
        )
    if args.action == "status":
        return project("status", args.project, args.target)
    if args.action == "on" and not TRUSTED and re.fullmatch("[a-z0-9][a-z0-9-]{0,63}", str(args.bundle)):
        data = kit()
        m = plan(data, str(args.bundle))
        files = {
            s["name"]: {k: base64.b64decode(v) for k, v in data["items"][s["name"]]["files"].items()}
            for s in m["skills"]
        }
        return project("on", args.project, args.target, m, files, dry_run=args.dry_run)
    if args.action == "off" and re.fullmatch("[a-z0-9][a-z0-9-]{0,63}", str(args.bundle)):
        return project(
            "off", args.project, args.target, dry_run=args.dry_run, bundle_id=identifier(str(args.bundle))
        )
    if args.action in ("inspect", "on", "off"):
        m, files = load(args.bundle)
        if args.action == "inspect":
            return m
        return project(args.action, args.project, args.target, m, files, dry_run=args.dry_run)
    data = kit()
    if args.action == "build":
        portable(args.output, data)
        return dict(path=str(args.output), skills=len(data["items"]))
    import research

    query = getattr(args, "query", None) or ""
    repo = research.repo_filter(query)
    terms = set(research.query_terms(query)) - {"multiagent"}
    references = []
    topics = set()
    if query:
        profiles = []
        if args.workflows:
            profiles = json.loads(args.workflows.read_text(encoding="utf8"))
        elif getattr(sys, "frozen_kit", None):
            with zipfile.ZipFile(sys.argv[0]) as archive:
                profiles = json.loads(archive.read("workflows.json"))
        hits = research.search(profiles, query)
        associations = research.related_topics(profiles)
        topics = {topic for t in terms for topic in associations.get(t, [])}
        references = [
            dict(
                {k: r[k] for k in ("name", "source", "revision", "status", "path", "repo", "signal", "line")},
                papers=[{"reference": s["reference"], "type": s["type"]} for s in r.get("studies", [])],
            )
            for r in hits
        ]
    if args.action in ("list", "search"):

        def score(x):
            return sum(
                4 * (t in x.get("title", x.get("name", "")).lower()) + int(t in json.dumps(x).lower())
                for t in terms
            )

        def rank(rows):
            if repo is not None:
                return [r for r in rows if repo and r.get("repo", "").lower() == repo]
            return sorted((r for r in rows if not terms or score(r)), key=lambda r: -score(r))

        return dict(
            references=references[: max(0, getattr(args, "limit", 10))],
            related_topics=sorted(topics),
            workflows=rank([dict(id=k, **v) for k, v in data["atlas"].items()]),
            skills=rank([{k: v for k, v in item.items() if k != "files"} for item in data["items"].values()]),
        )
    if args.action == "pack" and args.manifest:
        if args.preset or args.skill or args.name or args.query:
            parser.error("Use a manifest or a new selection")
        m = (
            json.load(sys.stdin)
            if str(args.manifest) == "-"
            else json.loads(args.manifest.read_text(encoding="utf8"))
        )
    else:
        m = plan(data, args.preset, args.skill, args.name)
        m["references"] = references[:3]
    if args.action == "plan":
        return m
    pack(data, m, args.output)
    return dict(
        id=m["id"], archive=str(args.output), sha256=hashlib.sha256(args.output.read_bytes()).hexdigest()
    )


if __name__ == "__main__":
    try:
        print(json.dumps(run(), indent=2))
    except (ValueError, OSError, KeyError, TypeError, AttributeError, zipfile.BadZipFile) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        sys.exit(1)
