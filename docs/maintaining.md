# Maintaining Skill Finder

## Refresh the public catalog

1. In GitHub, open **Actions → Update public skill catalog → Run workflow**. Choose `main`, enable **Publish** and keep **Resume** on to continue the queue. Turn Resume off for a fresh search.
2. Download the new catalog prerelease files into a new folder. Run `sha256sum -c SHA256SUMS` there. Check `summary.json` for pending files, a stop reason and any optional errors. If the crawl stopped early, review the cause before updating the app.
3. In a pull request, update the catalog links in `README.md` and `docs/catalog.md`. Set `app/index-source.json` to the new tag and the SHA-256 of `app-index.json.gz` from the manifest. Check the app build and tests before merging.
4. Merging a new pin into `main` also publishes a skills release. The build verifies the index checksum and bundles the index in `skill-finder.zip` and `skill-finder.skill`. Both those downloads and `all-skills.zip` include the current ranking and installer code and PyYAML 6.0.5. The combined archive downloads the pinned index on first search. Copies that people already installed read `app/index-source.json` on `main` about once a day and switch to a newer index after verifying its checksum. Publish the catalog release before merging its pin, and keep the index row fields they need. Keep generated copies out of the source folder.

## Sync the reviewed skills

1. In **Actions → Sync skills → Run workflow**, choose `main` and start the run.
2. Read the job summary even if no pull request opens. Check for blocked skills, failed downloads and missing upstream folders.
3. If a pull request opens, review the changed files, scripts, licenses and source pins. Merge only after the checks pass and you trust the changes. Changes under `skills/` trigger the skills release workflow.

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

## Set up a copy

1. Fork this repository or push a copy to GitHub. In a public repository, the discovery topics, issues and workflow logs are public.
2. In **Settings › Actions › General**, enable **Allow GitHub Actions to create and approve pull requests** so sync can propose changes. The workflows declare the permissions they need. The default token permissions can stay read-only.
3. Enable workflows in **Actions**. Start discovery manually. Sync runs manually or when sources.yaml changes on main. Neither workflow has a schedule.
4. Optionally, store a fine-grained personal access token with read-only access to public repositories as an Actions secret named `SKILLS_SEARCH_TOKEN`. It enables code search and copy counts.

## Run it locally

```bash
python -m pip install PyYAML==6.0.5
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
