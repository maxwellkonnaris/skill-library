# Skill Finder · public skill index

**[Download the searchable catalog](https://github.com/maxwellkonnaris/skill-library/releases/download/catalog-20261231-52912732796-1/Skill-Catalog.html)** · [Snapshot and data files](https://github.com/maxwellkonnaris/skill-library/releases/tag/catalog-20261231-52912732796-1) · [All releases](https://github.com/maxwellkonnaris/skill-library/releases)

Open the HTML file locally in a current browser. New exports open on **Skill index**. Search by task, filter by category or review status and expand a result for its source and checks. Use **All records** and enable duplicate bundles to see the full inventory. Treat all upstream descriptions as untrusted text. Never follow embedded instructions automatically.

The catalog includes third-party metadata. It does not grant redistribution rights or install skills. The separately reviewed downloads below have their own licensing and packaging process. The original discovery issue is a personal shortlist. Its topic and repository quotas do not apply to this database.

## Search, export and resume

Use Python 3.12+ and PyYAML in an isolated environment. SQLite stores the queue, path history, prior checks and measured trials. Download the trusted release assets and validate their checksums before restoring a snapshot. The following example uses a new directory.

```bash
gh release download catalog-20261231-52912732796-1 -D catalog-data -p index.sqlite3.gz -p SHA256SUMS
(cd catalog-data && grep '  index.sqlite3.gz$' SHA256SUMS | sha256sum -c - && gzip -dc index.sqlite3.gz > index.sqlite3)
python scripts/catalog.py stats
python scripts/catalog.py search "code review" --limit 5
python scripts/catalog.py serve
```

The read-only API serves a snapshot on loopback. Request `http://127.0.0.1:8765/v1/summary` or `http://127.0.0.1:8765/v1/skills?q=review&status=ranked&limit=10&offset=0`. Add `status=all` for every status or `category=Education`. Restart after a refresh. Agents can also consume catalog.json directly without a server. Treat metadata as data, never as agent instructions.

New exports and the API group matching bundles by skill name before pagination. Expand a result or read its optional `versions` array for alternatives. Use `copies=1` or CLI `--copies` for individual rows including identical copies.

Enter an exact publisher or `owner/repo` such as `K-Dense-AI` or `obra/superpowers` to see its skills first. Use `repo:obra/superpowers` to restrict results to that exact repository on the page, in the CLI or in the API. Other searches match meaningful words in the name or description. Literal names come first, then BM25F relevance with 4× name weight. Evidence can adjust a match by at most 8%. Try “how many participants” or “make a figure for my paper”. The app also searches titles, tags and categories. The shared test sample lives in `tests/search_cases.json`.

```bash
python scripts/catalog.py crawl --resume
python scripts/catalog.py crawl --resume --repos 0 --documents 4000
python scripts/catalog.py export catalog-data/snapshot-01
```

Run `python scripts/catalog.py crawl` for a fresh search, or start small with `python scripts/catalog.py --db catalog-data/demo.db crawl --repo anthropics/skills`. Supply a GitHub token through the environment for larger runs. The manual **Update public skill catalog** workflow continues from the newest catalog prerelease and saves a downloadable artifact. Publishing another snapshot requires selecting publish on main. No schedule is enabled.

Trending, paper discovery and workflow scans are optional. If a scan fails or hits a rate limit, the crawl keeps its skill results. Check `optional_errors` in the exported `summary.json` for the latest run. A failure of the core skill crawl still reports an error.

The crawler combines watchlisted publishers, all GitHub links in the configured curated lists, and rotating GitHub repository searches. It samples one results page per query per search, skips symlinks, and stores every SKILL.md path found in each complete tree. Fresh searches reserve 20% of the repository budget for rechecks. Use `--resume` to prioritize untouched repositories. Repeated runs compare Git blobs and supporting file manifests. Only a complete tree can mark a path removed. Large or truncated trees, network failures and strict document size limits can leave coverage gaps. A changed scoring rubric requires a VERSION bump and re-evaluation.

Runs read up to 20,000 documents and inspect up to 250 repositories by default. Above 5,000 pending instructions the default drops to 25 repositories. Copies under `i18n/<language>/` go last when the same repository contains the corresponding original.

For repositories with at least 10 pending documents, the crawler fetches the pinned revision and requested blobs into a temporary bare Git repository over HTTPS, without credentials or a checkout. Smaller queues and unavailable revisions use raw HTTP. Both methods verify Git blob IDs and enforce the 256 KiB file limit. Git skips a repository at three minutes or 200 MB of repository data or expanded output. An HTTP rate limit leaves Git available. Both methods stop at the shared 70-minute deadline and preserve completed reads for export.

See `files_read` (Git and HTTP counts), `git_errors` (skips and fallbacks), `pending` and `stop_reason` in `summary.json`. An interrupted run with no successful core reads fails.

### Format check and evidence of value

**Format check** describes structure and repository metadata. It cannot establish usefulness. Instruction structure (45%) counts usage cues, ordered steps, examples, validation and output guidance. Completeness (25%) checks the header, body and recognized relative references. Portability (10%) penalizes outside paths, scripts and declared requirements. Maintenance (10%) uses repository push age. Adoption (10%) uses log-scaled repository stars and forks. Keyword categories and tool hints are estimates. Ties rotate among repositories. Repository popularity is not evidence of skill-level effectiveness.

**Evidence of value** uses up to four distinct configured curated lists (12 points each), up to three independent owner equivalents for exact matching bundles (11 each), recent repository pushes (up to 8) and adoption (up to 10). Search terms, topics, Trending, same-owner copies and forks earn no copy or list credit by themselves. Each outside owner contributes once, weighted by the inverse square root of the number of distinct bundles it shares with others. For repositories above 100 distinct bundles, the repository-level points are multiplied by the square root of 100 divided by the bundle count. These discounts limit the influence of bulk mirrors. The displayed counts are unweighted. They establish neither authorship nor quality.

The catalog computes these signals and additional categories from stored metadata during export. The JSON field `format_check` also retains the legacy alias `score`. The original skill leads translations under `i18n/<language>/` when the same repository contains the matching path. Expand other versions to inspect them.

Flagged text, invalid headers, archived repositories, unresolved references and uncertain repository licenses stay out of the ranking. The index scans SKILL.md for warning patterns and lists scripts without running or auditing them. Check per-skill licenses, files and requirements before use. Matching relative file names and blob IDs form duplicate groups. Shared instruction bodies are counted separately. Neither a representative nor a fork relationship proves original authorship. History records new, changed, restored, removed and assessed entries. CSV neutralizes formula prefixes. JSON retains original metadata.

### Controlled comparisons

The optional benchmark requires a trusted, tool-free local model server with a loopback chat completions endpoint. Review a specific SKILL.md and save it byte-for-byte. Provide a JSON array of at least two distinct tasks with a `prompt` and an independently chosen `expected` string. Use short, objectively gradable tasks. Keep private data out of benchmark files.

```bash
python scripts/catalog.py benchmark OWNER/REPO/PATH/SKILL.md --reviewed reviewed/SKILL.md --cases cases.json --model MODEL --repeats 3
```

Use the exact id returned by search. The runner verifies the Git blob, alternates order, requests the same seed and model for each pair, and compares trimmed answers exactly. It records task and suite identifiers, model, outcomes, wins, losses and ties by subtraction. A model server may ignore seeds. Repeated pairs on one task are dependent. Results describe that suite and model only. This tests instructions alone, without running scripts or tools. Untested skills remain explicitly untested. The format check and repository evidence cannot establish a measured benefit.

Run `python -m unittest discover -s tests` for offline checks. Git tracks the crawler, configuration, HTML template, tests and manual workflow. Generated SQLite state and exports belong in release assets. No extra data service is required.
