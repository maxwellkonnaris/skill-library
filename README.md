# Skill library

A personal library of AI-assistant skills (SKILL.md folders) that stays up to date by itself.

- **Your skills, current:** every week, each skill in `sources.yaml` is copied from its upstream repo. Changes arrive as a pull request with a safety report, so nothing changes until you merge it.
- **New skills, found for you:** every week, a search across curated lists, a watchlist of publishers and GitHub itself scores new skills against your topics and posts the best as an issue.
- **Download any time:** every merge publishes a release with each skill packaged as a `.skill` file, plus one zip of everything.

See [CATALOG.md](CATALOG.md) for what is in the library now.

## Download the latest skills

Open the repo's **Releases** page and take the latest release:

- **Claude (web or desktop):** download a `.skill` file and upload it on the Plugins page (**Add › Upload plugin**).
- **Claude Code:** unzip `all-skills.zip` into `~/.claude/skills/`.
- **Codex:** unzip `all-skills.zip` into `~/.agents/skills/`.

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

1. **Watchlist:** publishers you trust, checked in full every week.
2. **Curated lists:** every repo linked from lists such as awesome-agent-skills and awesome-academic-skills. Big general lists only contribute links whose line mentions one of your topics.
3. **GitHub topic search:** repos tagged `agent-skills`, `claude-skills`, `skill-md` and similar.
4. **GitHub keyword search:** queries such as "claude skills academic".
5. **SKILL.md code search (optional):** every public SKILL.md that mentions your topic words, including skills that no list or tag points to. It needs a personal token; see setup step 4.

The pool is usually several hundred repos, more than one run can inspect. Each run takes the watchlist first, then repos it has never inspected, then the ones checked longest ago (`discovery-state.json`). Within a few weeks the whole pool is covered, and newly appearing repos are picked up the following week.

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
| Published tests | 10 | `evidence.yaml`, a short hand-kept list of skills a benchmark or paper has tested |

The slower checks (copies, Hacker News, Reddit) run only for the 50 front-runners each week.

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

These signals measure how much people use and endorse a skill, not whether it helps your own work; only trying it shows that. When you add a skill, the sync runs the full safety scan on **every file** before it reaches your pull request:

- **Blocks the update:** piping downloads into a shell, decoding hidden code, reading SSH or cloud credentials, prompt-injection phrases.
- **Reports for your review:** network requests, running other programs, reading environment variables.

## Set up (once)

1. Create a **private** GitHub repo and push this folder to it. Private avoids any question about redistributing other people's skills, since some are licensed for non-commercial use only.
2. In the repo's **Settings › Actions › General**, under "Workflow permissions", select **Read and write permissions** and tick **Allow GitHub Actions to create and approve pull requests**.
3. Open the **Actions** tab, enable workflows if asked, and run **Sync skills**, **Release skills** and **Discover skills** once by hand. After that they run every Monday.
4. Recommended: create a fine-grained personal access token (free) with read-only access to public repositories. Save it as a repository secret named `SKILLS_SEARCH_TOKEN` (**Settings › Secrets and variables › Actions**). It turns on the SKILL.md code search and the copy counts.

## Run it locally

```bash
pip install pyyaml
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
