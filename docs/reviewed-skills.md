# Reviewed skills

## Download the latest skills

Open the [latest skills release](https://github.com/maxwellkonnaris/skill-library/releases/latest) and download `all-skills.zip` or an individual `.skill` file.

- **Claude (web or desktop):** use an individual package where your client supports skill uploads. Check the accepted archive format first.
- **Claude Code:** extract the archive separately, inspect it and copy only the folders you want into `~/.claude/skills/`. Preserve existing copies.
- **Codex:** extract the archive into a temporary folder. Review the scripts and copy the skill folders you want into `~/.agents/skills/` for personal use or `.agents/skills/` for a project. Check for existing folders with the same names first.

The skill-finder skill searches the full index for a task or a paper. It can also check, install and undo a skill, after you say yes.

## Desktop app and offline edition

[Download Skill Finder 0.2.0](https://github.com/maxwellkonnaris/skill-library/releases/tag/finder-v0.2.0) · Unsigned release. Windows and macOS may block the native builds. The HTML edition works without installation.

Find a skill for a task, check what it needs and save it for your assistant. The offline edition opens as a single HTML file. The desktop edition adds personal-folder management, installation, rollback and optional GitHub discovery.

**Start with the [app guide](../app/README.md)** for downloads, source builds and verification. The [catalog](../CATALOG.md) lists the released skills. The individual `skill-finder.skill` is a catalog assistant for chat. The desktop application and the offline HTML are separate products.

The library’s maintainer workflows use manual discovery and manual or source-triggered synchronization. Sync proposes changes in a pull request. Changes to `skills/` on main trigger checked skill archives. Application packages have a separate build workflow.

### Run with npm

With Node.js 20 or newer, run the [npm archive](https://github.com/maxwellkonnaris/skill-library/releases/download/finder-v0.2.0/maxwellkonnaris-skill-finder-0.2.0.tgz) without a GitHub login.

```sh
npx --yes https://github.com/maxwellkonnaris/skill-library/releases/download/finder-v0.2.0/maxwellkonnaris-skill-finder-0.2.0.tgz
```

The launcher uses Python 3.12+ for desktop features when available. Otherwise it opens the offline edition. Add `--smoke-test` for a self-check or `--offline` to use the browser-only edition. The package has no npm runtime dependencies or install scripts. Its checksum is in the accompanying `.tgz.sha256` file.

[Package usage and registry installation](../distribution/npm/README.md) · GitHub Packages still has RC 1.
