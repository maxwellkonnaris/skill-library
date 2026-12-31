# Research and workflows

## Papers and comparative evidence

Open **Papers & evidence** in a catalog export. Choose **Reviewed studies** for source-checked summaries or **Independent reports** to restrict these to outside evaluators. Filter by measured cost, failure rates, single-agent baseline or architecture. Expand a study for its comparator, design, uncertainty and replication limits. **Explore workflow** opens the pinned diagram. **Save reference** keeps the workflow and paper links with a project bundle. **Download results JSON** saves all matches across pages.

The starting collection covers [multiagent debate](https://arxiv.org/abs/2305.14325v1), [an independent debate comparison](https://arxiv.org/abs/2311.17371v3), [Co-STORM](https://aclanthology.org/2024.emnlp-main.554/), [Agent Laboratory](https://arxiv.org/abs/2501.04227v2), [The AI Scientist](https://arxiv.org/abs/2408.06292v3), [an independent rerun on a recommender task](https://arxiv.org/abs/2502.14297v2) and [CMBAgent](https://arxiv.org/abs/2412.00431v2). The independent studies changed settings. Neither establishes exact replication. CMBAgent’s developers reproduced an external analysis themselves. A stage completion rate, preference, prediction accuracy and executable manuscript count measure different outcomes. Compare like tasks and budgets before drawing conclusions.

For an offline check in an exported catalog, run `python skill-finder.pyz papers --scope independent`. The initial collection returns two reports in JSON. A source checkout also supports the following commands.

```bash
python scripts/catalog.py --db catalog-data/research.db papers --measure "Single-agent baseline"
python scripts/catalog.py --db catalog-data/research.db discover-papers "data analysis" --limit 12 --pages 3
python scripts/catalog.py --db catalog-data/research.db papers --scope candidates --architecture Sequential
python scripts/catalog.py --db catalog-data/research.db export catalog-data/paper-snapshot
```

Use your existing catalog database to combine skills and papers. A new database starts with the built-in studies. A fresh unscoped `crawl` searches for multi-agent scientific discovery with five results requested per provider. Resume, explicit limits, repository-only and skills-only crawls skip new publication searches. Searches send the topic to [arXiv](https://info.arxiv.org/help/api/user-manual.html), [OpenAlex](https://developers.openalex.org/), [Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/) and [Europe PMC](https://www.ebi.ac.uk/training/online/courses/embl-ebi-programmatically/europe-pmc-programmatically/). Restrict with repeatable `--provider arxiv|openalex|crossref|europepmc`. Use public topics only. An optional `OPENALEX_API_KEY` goes only to OpenAlex. Errors identify unavailable sources and retain earlier records.

Each search requests one page of 1–50 records per provider. Candidates need multi-agent language and all topic terms in the title or available metadata. Coverage depends on indexing, abstract availability and ranking. The collector extracts architecture and evaluation cues, short quantitative excerpts and GitHub links. `--pages N` reads up to ten additional arXiv HTML pages for missing links. `--scan-repos N` opts into static inspection of up to ten linked public repositories with a shared budget of 15 files per repository. The scanner never runs linked code. Some links identify dependencies or cited work. Matching a repository alone never attaches a study to a workflow.

SQLite stores the latest hits per provider, record and topic in `paper_hits` and the built-in comparisons from `scripts/guides.yaml` in `reviewed_studies`. The `papers.json` export preserves provider, topic, time and source links in `origins`. It groups records by arXiv identifier or DOI and groups candidate versions by exact case-insensitive title. Titles can conflate distinct works. Only reviewed entries have `study`, including numeric `outcomes` with units in their keys. Newly discovered results require source review before inclusion. The local API supports `/v1/papers?scope=independent&limit=10` with optional `q`, `measure`, `architecture` and `offset`. The portable CLI reads the same snapshot offline. User-supplied `import-evidence` reports remain attached to their pinned workflow profiles and separate from the built-in review.

## Research discovery and evidence

**My research** stores topics locally when browser storage permits. Download a shortlist to compare its top matches with a future export. New entries can reflect a ranking change. **Compare** exports up to three complete profiles. The atlas plans are proposals, separate from detected source workflows. Each has a human checkpoint and a failure mode. These combinations have no measured performance guarantee.

Workflow search uses phrase normalization, task tags, indexed vocabulary and related topics shared by at least three repositories. Ranking favors documented roles, early task declarations, named handoffs and source guides. Query results group similar same-name profiles using normalized text or at least 95% vocabulary overlap for longer files. This can miss paraphrases or group distinct variants. Repository file maps link same-revision references. A unique filename match is labeled inferred. File references alone do not establish execution order.

```sh
python scripts/catalog.py scan-workflows --refresh --documents 500
python scripts/catalog.py scan-workflows --sources research-repos.json --repos 8 --documents 80
python scripts/catalog.py index-text --limit 25
python scripts/catalog.py search-text '"analysis plan"'
python scripts/catalog.py import-evidence evaluations.json
```

`--refresh` revisits pins from previous detector versions. `--sources` takes a JSON list such as `["stanford-oval/storm"]` for curated projects and paper companions. The optional SQLite FTS5 index reads eligible Markdown, text and reStructuredText supporting files and skill instructions from repositories marked MIT or Apache-2.0. License metadata is a screening heuristic. Review rights before reuse. The index stays in a separate local `*.text.sqlite3` file outside exports. Search results can include earlier revisions.

An evidence file is a JSON array. Each object needs a `source` matching a pinned workflow URL, an HTTPS `reference`, a `type` of `Author report`, `Independent report` or `Local evaluation`, and text values for `baseline`, `metric`, `result`, `design`, `cost`, `uncertainty`, `replication` and `failures`. Use `Unknown` where appropriate. Imported records appear in subsequent exports, so include only publishable information. The Co-STORM guide contains a worked example of a reported preference study. Imported claims are attributed and unverified. Benchmark mentions alone are never converted into measured results.

## Workflow explorer

In the linked **Skill-Catalog.html**, choose **Workflows**. Search for Arbor, click Executor, then follow an arrow to its pinned source. Compare up to three profiles. Try “How are people using multiple agents for statistical analysis?” Search normalizes common question words and synonyms. It still requires all remaining terms to match. The multi-agent query checks a dedicated classification to avoid incidental word matches.

**Suggested teams** uses the current search and filters to select a starting task and related workflows. Six preset plans supply the starting roles. Matched evidence and task labels can add relevant reviewers. Candidates need a ranked skill with the requested name. Search terms in descriptions help order candidates, with K-Dense preferred on ties. Choose a different task to ignore the current search. Missing roles stay visible. No compatibility or performance test is implied.

The source guides in `scripts/guides.yaml` are editorial readings of specific revisions. Each role, link and evidence label points to a source line. A guide may summarize a larger team as one role. The two Scholar guides need licensing and file review. A paper link, a reproducibility checklist or a benchmark mention does not demonstrate superiority over a single agent.

### Build or extend a snapshot

Use Python 3.12+ with PyYAML. The following commands work in a fresh checkout. Use the restored catalog database described below to include the existing skill index and suggested skill matches. The first scan can also start with an empty database.

```bash
python scripts/catalog.py scan-workflows --repo stanford-oval/storm --documents 10
python scripts/catalog.py scan-workflows --query "multi-agent scientific research" --repos 4 --documents 30
python scripts/catalog.py scan-workflows --indexed --documents 100
python scripts/catalog.py workflows --filter "Architecture=Parallel" --filter "Role=Executor"
python scripts/catalog.py export catalog-data/with-workflows
```

The normal skill crawler inspects the contents of newly assessed SKILL.md files. Existing cached assessments can be backfilled in bounded batches with `--indexed`, starting with likely matches. Run the standalone scanner explicitly for other repository files. It accepts repeated `--repo` options and public GitHub repository search with `--query`. It samples supported files across directories and file types, skips symlinks and archived repositories, and never imports upstream code or runs notebooks. Only code and Markdown cells contribute notebook signals. Links to notebooks identify the one-based cell in the interface. Other links use GitHub line numbers. The separate scanner limits each file to 512 KiB and retains prior pins on failures. Repeat a command to skip unchanged files and read more. A size limit, incomplete tree, rate limit, failed read or a finite scan budget can leave gaps. Inspect the reported errors.

### Interpret the profiles

The default `crawl` command used by the manual catalog Action runs both scans before export. One batch checks up to 4,000 eligible indexed files from earlier snapshots. Another reads up to 160 files from a watchlist, including files outside skill directories. Fresh crawls also search GitHub for scientific agent repositories. Resumed crawls skip this search. Use `--skills-only` to skip both extra batches. Supplying `--repo`, `--repos` or `--documents` also keeps the crawl limited to its original scope. The larger limit only applies to indexed-only scans. The Action restores the latest published snapshot, so unpublished runs do not automatically carry their progress to the next run. Local scans resume using the same database. A scanner version change makes older detections eligible for a fresh read.

Under **More filters → Diagram**, choose **Source endpoints** for links with both endpoints in the source (these may include tools or process steps), **Named target** for a role or task with an unspecified caller, or **Generic dispatch** for an unnamed agent. **Caller** is a placeholder for the invoking context. An arrow represents a possible relationship in text, not observed execution. Use **Source guide** for the manually mapped examples. The CLI and API accept the same values with the field name `diagram`.

Automatic profiles describe one file at a time. The scanner recognizes dispatch language, role names, named calls, explicit arrows, graph edges and simple dependency or handoff fields. Agent definition fields link to instructions, tools, inputs and outputs when identified. Terms across the file supply filter labels. A hybrid label means several architecture cues occurred together. Examples can trigger matches, tools can appear as nodes and implicit interactions or dynamic code may be missed. Related files share a repository and revision. A link between them is not assumed. Automatic profiles remain separate from source guides, which override the same pinned file. Evidence is unverified and unknown fields are left unknown.

The export includes `workflows.json`, counts under `summary.workflows`, and the combined `catalog.json`. The existing local server supports `/v1/workflows?q=arbor&Architecture=Parallel&limit=10`. Use exact labels for Task, Architecture, Role, Coordination, Verification, Human involvement, Framework, Evidence, kind and signal. The CLI uses the same field names. No new runtime service, model, API key or agent runner is required for offline use. Large generated snapshots stay outside Git.

For an offline smoke test, run `python -m unittest discover -s tests`. It should finish with `OK`. The guide and scanner tests cover role and dependency extraction, misleading text, notebook outputs, scan budgets, pinned sources, public repository selection and incremental reads.

## GitHub Trending

Open **Trending** in the exported catalog to browse repositories across all languages. **Whole month** combines every saved list for the selected UTC calendar month, counting each repository once per daily list. Choose a dated ranking to see the original order. The monthly rankings come directly from [GitHub’s This month page](https://github.com/trending?since=monthly). A repository can appear there without appearing in any saved daily list. Trending status never increases a skill’s review score.

Regular `crawl` and `crawl --resume` runs save the first successful monthly and daily snapshots of the UTC day. Missing daily lists are recovered from a [third-party archive](https://github.com/antonkomarev/github-trending-archive) pinned to a commit. A regular crawl also fills gaps in the preceding month if it already has observations. Historical daily lists contain ranks only. They cannot reconstruct past monthly rankings, star gains or intraday changes. Check the missing dates and source links for coverage.

```sh
python scripts/catalog.py trending
python scripts/catalog.py trending --month 2026-11
python scripts/catalog.py crawl --resume
python scripts/catalog.py export catalog-data/trending-snapshot
```

The first two commands collect lists and queue repositories. The third keeps the skill queue in order. Repositories found only through Trending can use at most 10% of the repository budget, rounded down. Mixed sources and repositories with known active skills stay in the regular queue. Within the Trending allowance, new monthly entries take priority over daily entries. Up to two inspected Trending repositories also join the workflow scan per run. Explicit crawl limits, `--repo` and `--skills-only` skip collection. The manual catalog Action has no schedule. Reuse the database to retain earlier monthly snapshots.

The export includes `trending.json` and per-month coverage under `summary.trending`. The local API serves `/v1/trending` and `/v1/trending?month=2026-11`. Skill counts include pending paths. Workflow matches depend on which files have been read. A full set of daily lists does not imply that every repository or file was readable.
