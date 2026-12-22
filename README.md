# Skill Finder and skill library

[Download Skill Finder 0.1.0 RC 1](https://github.com/maxwellkonnaris/skill-library/releases/tag/finder-v0.1.0-rc.1) · Unsigned prerelease. Windows and macOS may block the native builds. The HTML edition works without installation.

Find a skill for a task, check what it needs and save it for your assistant. The offline edition opens as a single HTML file. The desktop edition adds personal-folder management, installation, rollback and optional GitHub discovery.

**Start with the [app guide](app/README.md)** for downloads, source builds and verification. The [catalog](CATALOG.md) lists the released skills. The individual `skill-finder.skill` is a catalog assistant for chat. The desktop application and the offline HTML are separate products.

The library’s maintainer workflows use manual discovery and manual or source-triggered synchronization. Sync proposes changes in a pull request. Changes to `skills/` on main trigger checked skill archives. Application packages have a separate build workflow.

### Run with npm

With Node.js 20 or newer, run the [npm archive](https://github.com/maxwellkonnaris/skill-library/releases/download/finder-v0.1.0-rc.1/maxwellkonnaris-skill-finder-0.1.0-rc.1.tgz) without a GitHub login.

```sh
npx --yes https://github.com/maxwellkonnaris/skill-library/releases/download/finder-v0.1.0-rc.1/maxwellkonnaris-skill-finder-0.1.0-rc.1.tgz
```

The launcher uses Python 3.12+ for desktop features when available. Otherwise it opens the offline edition. Add `--smoke-test` for a self-check or `--offline` to use the browser-only edition. The package has no npm runtime dependencies or install scripts. Its checksum is in the accompanying `.tgz.sha256` file.

[Package usage and registry installation](distribution/npm/README.md)

## Download the latest skills

Open the repo's **Releases** page and take the latest release:

- **Claude (web or desktop):** use an individual package where your client supports skill uploads. Check the accepted archive format first.
- **Claude Code:** extract the archive separately, inspect it and copy only the folders you want into `~/.claude/skills/`. Preserve existing copies.
- **Codex:** extract the archive into a temporary folder. Review the scripts and copy the skill folders you want into `~/.agents/skills/` for personal use or `.agents/skills/` for a project. Check for existing folders with the same names first.

The `skill-finder` skill carries the catalog inside it. Once it's added, ask Claude "which skill should I use for …?"

## Add or remove a skill

Edit `sources.yaml`:

```yaml
  - name: fetch-bib               # the skill's own name from its SKILL.md
    repo: MilkClouds/fetch-bib    # upstream GitHub repo
    path: .                       # folder holding SKILL.md ("." for the repo root)
    category: Literature and citations
```

Commit to `main`. The sync runs right away and opens a pull request with the skill and its safety report. Delete an entry to remove a skill.

Discovery issues include a ready-made snippet for each candidate.

## How new skills are found

`scripts/discover.py`, configured in `discovery.yaml`, builds a pool of candidate repos from:

1. **Watchlist:** publishers checked first on each run, subject to the per-repository cap.
2. **Curated lists:** every repo linked from lists such as awesome-agent-skills and awesome-academic-skills. Big general lists only contribute links whose line mentions one of your topics.
3. **GitHub topic search:** repos tagged `agent-skills`, `claude-skills`, `skill-md` and similar.
4. **GitHub keyword search:** queries such as "claude skills academic".
5. **SKILL.md code search (optional):** public SKILL.md search results matching your topic words, including skills that no list or tag points to. It needs a personal token; see setup step 4.

The pool is usually several hundred repos, more than one run can inspect. Each run takes the watchlist first, then repos it has never inspected, then the ones checked longest ago (`discovery-state.json`). Coverage depends on run frequency, API access and the configured limits.

## How candidates are ranked

Each SKILL.md found gets two scores. The issue ranks candidates by **overall = 60% value + 40% fit** and shows the evidence behind each one.

**Value (0–100): evidence that people find the skill useful.** All of it is free to collect:

| Signal | Points | Where it comes from |
|---|---|---|
| Curated lists that include it | up to 25 | The lists in `discovery.yaml`. A link to the exact skill counts fully; a link to a whole multi-skill repo counts half. |
| Stars and forks | up to 20 | GitHub |
| Copies in other people's repos | up to 20 | Identical copies found while searching, plus GitHub code search for the skill's opening words (needs the free `SKILLS_SEARCH_TOKEN`) |
| Hacker News and Reddit mentions | up to 15 | Free public search APIs (Reddit sometimes refuses requests from GitHub's servers; then it's skipped) |
| Maintenance | up to 10 | Last push within 90 days (10) or a year (5); archived repos get 0 |
| Published tests | 10 | `evidence.yaml`, only a matching skill path earns points. Collection studies provide context only |

The slower checks (copies, Hacker News, Reddit) run only for the 50 front-runners per run.

**Fit (0–100): how well the skill is made for your purposes.** It rewards:

- a clear "when to use" description,
- a SKILL.md under 500 lines,
- no references to files outside its folder,
- step-by-step rules and checks rather than general advice,
- how many of your topic words its name and description match.

**Filtered out before scoring:**

- **Rejected:** a missing or broken header, prompt-injection phrases, or no license (non-watchlist repos).
- **Tool-specific:** skills built around one library, CLI, API, file format or a named list of tools. Detected from `tool_keywords` and from the description's wording. They're listed, folded, at the bottom of the issue.

**Flags** point out what to check by hand: possible lookalike repos, same name as a skill you already have, scripts to read, archived repos.

These scores estimate popularity and fit. Try a skill on a familiar task before relying on it. When you add a skill, sync checks supported text and code files for patterns that need review.

- **Blocks the update:** piping downloads into a shell, decoding hidden code, reading SSH or cloud credentials, prompt-injection phrases.
- **Reports for your review:** network requests, running other programs, reading environment variables.

## Licensing and redistribution

The [MIT license](LICENSE) covers the library's original code, documentation and local `skill-finder` skill. Each third-party skill keeps its own license and attribution. See the [catalog](CATALOG.md) and the license files inside each folder. Retain these notices when redistributing copies.

Discovery lists candidates for review. Only skills accepted by sync and merged into `main` are packaged. The automated policy accepts the reviewed MIT and Apache-2.0 texts. It compares the full terms after whitespace normalization and allows the MIT copyright year and holder to vary. Other licenses can allow sharing but need a separate review here.

Sync checks the skill and its upstream parent directories on each run. It copies inherited license and notice files, and includes them in the content hash. Missing, ambiguous, unrecognized or conflicting terms block an update, as does a change of license type. The last accepted copy stays in place. Check `reports/sync-report.md` for the reason and review the source at the pinned revision before changing the policy. Check individual files for additional rights or restrictions that automated checks may miss.

Pull requests and pushes to `main` run the license checks. The release build independently checks the packaged files against `skills.lock.json` before writing archives. To check locally without updating the library or writing packages, run `python3 scripts/build_release.py --check` with PyYAML installed.

## Set up a copy

1. Fork this repository or push a copy to GitHub. In a public repository, the discovery topics, issues and workflow logs are public.
2. In **Settings › Actions › General**, enable **Allow GitHub Actions to create and approve pull requests** so sync can propose changes. The workflows declare the permissions they need. The default token permissions can stay read-only.
3. Enable workflows in **Actions**. Start discovery manually. Sync runs manually or when sources.yaml changes on main. Neither workflow has a schedule.
4. Optionally, store a fine-grained personal access token with read-only access to public repositories as an Actions secret named `SKILLS_SEARCH_TOKEN`. It enables code search and copy counts.

## Run it locally

```bash
pip install pyyaml
python scripts/build_release.py --check  # verify licenses and locked contents
python -m unittest discover -s tests     # run offline checks
python scripts/sync.py            # update skills/, CATALOG.md, skills.lock.json
python scripts/build_release.py   # package into dist/
GITHUB_TOKEN=... python scripts/discover.py   # write reports/candidates.md
```

## Files

| File | What it is |
|---|---|
| `sources.yaml` | The skills you track |
| `discovery.yaml` | Where to search, your topics, tool keywords, limits |
| `evidence.yaml` | Skills a published benchmark or paper has tested |
| `skills/` | The skills themselves (synced copies plus `skill-finder`) |
| `CATALOG.md` | Generated list of every skill |
| `skills.lock.json` | Exact upstream commit and license of each skill |
| `discovery-state.json` | When each candidate repo was last inspected |
| `reports/` | Latest sync report and discovery results |
