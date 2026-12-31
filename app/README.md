# Skill Finder 0.2.0 · Unsigned release

Skill Finder opens in your browser and runs on your computer. Start with **Personalize**, choose your assistant and interests, and try “How many participants do I need?” Open **Estimate sample size** to see its prompt, Python requirements, files and source.

## Choose a download

[Download Skill Finder 0.1.0](https://github.com/maxwellkonnaris/skill-library/releases/tag/finder-v0.1.0) or [get the npm archive](https://github.com/maxwellkonnaris/skill-library/releases/download/finder-v0.1.0/maxwellkonnaris-skill-finder-0.1.0.tgz).

- **Skill-Finder-Offline.html** works without Python, a server or a login. Save it and open it in a current browser with JavaScript enabled. You can search, save, rate and export individual skills or whole collections. Keep the file in one place. Browser storage for local files varies, and private browsing may discard settings.
- **Skill-Finder-Linux-x86_64** is the standalone desktop launcher. Allow it to run as a program in your file manager and open it. No FUSE or separate Python is needed. The browser tab connects to a private address on this machine. Use the power icon to quit. With no active tab the launcher normally stops after five minutes.
- **Skill-Finder-Linux-x86_64.AppImage** contains the same launcher. On a system without FUSE, prefer the plain executable or use the AppImage runtime’s `--appimage-extract-and-run` option.
- **Windows x64** uses the EXE. The universal Mac disk image works on both Apple silicon and Intel. The Windows EXE has no publisher signature and the Mac app lacks Developer ID signing and Apple notarization. If your OS blocks launch, keep its protections on and use the offline HTML download.

The HTML edition and the desktop app store their settings separately. Use the desktop app for personal-folder scans, installs, rollback and on-demand GitHub requests.

## Start from a paper

On the search page, choose **Start from a paper** and drop a PDF (up to 50 MB and 300 pages) or paste an abstract. For scanned, protected or damaged files, paste text instead. Both editions read the paper locally without an AI service. The app never uploads or saves the paper or its text.

Open a topic to see the matched words. Author keywords rank first, followed by the title, abstract and body. The counts show actual matches. Check the excerpts and add or remove topics to refine the suggestions. Choose skills to save as a collection or copy a prompt with the four goals and skill names. The prompt leaves out the paper. Open each index skill separately to review it before installing.

## Add a skill

1. Choose your assistant. Local targets are [Codex](https://developers.openai.com/codex/skills/) at `~/.agents/skills`, [Claude Code](https://code.claude.com/docs/en/skills) at `~/.claude/skills` and Cursor at `~/.cursor/skills`. Other assistants use manual export. Support for a file format does not guarantee that all referenced tools are available.
2. In **My library**, scan the selected personal folder. This checks its immediate children only. Project, enterprise, synced and nested installations may be missing. The scan compares names and file contents. It cannot confirm which skills the assistant has activated.
3. Open a released skill, check its requirements and inspect the files. Only click **Review install** and confirm if you trust the source. Automated checks cannot establish safety. Skill Finder never runs the skill, installs its Python dependencies or sends the starter prompt.
4. Reopen the assistant and verify that it recognizes the skill. For a manual install, unzip the ZIP in a temporary folder first. A .skill export contains the same archive bytes with a different filename. Preserve any preexisting copy.

For a collection, scan first so installed folders are omitted. New installs refuse independent copies, linked destinations and local edits. **Undo install** moves the managed copy out of the active folder. **Rollback** restores the previous managed version. Replacing a bundle with a different version makes its changed managed skills eligible for review. A different bundle can be older. The application compares content, not version order. Only one running session should modify a library at a time.

If you removed a managed folder by hand, scan again in **My library**. **Review reinstall** opens the same source when it is available. Reinstalling starts a new undo history. **Clear record** forgets the missing installation and its rollback records, leaving files on disk. Source records live in a separate SQLite table so RC 1 can still write its five-column receipts.

## How search and recommendations work

**All** searches reviewed packages, the shortlist and the embedded public index together. **Reviewed** identifies the packaged library. **From the index, not reviewed** marks third-party metadata. You can bookmark an indexed result or inspect its pinned GitHub source. Entries are identified by repository and file path. The snapshot date and count appear above the results.

In the desktop app, choose **Check files** on an index entry. The app requests the recorded commit and its tree from GitHub, then downloads only that skill folder and applicable parent licensing files. It verifies each Git blob, checks the complete license terms and scans the folder. The limits are 100 files, 2 MB per file and 8 MB total. Linked files, truncated trees, unsafe names and blocked patterns prevent installation. The offline HTML and unsupported names remain view-only.

If the header names a different license, the app shows both. The header may describe the tool instead of the skill. Check the source before sharing or changing the files. You must confirm the difference separately. This is available only when the license file passes full verification and the header names MIT, MIT-0, Apache-2.0, BSD-2-Clause, BSD-3-Clause or ISC. Other header licenses require review outside the app. The original files are preserved.

Inspect the source, commit, license, file list, scripts and warnings before choosing **Confirm install**. Passing the checks does not prove a skill is safe. Confirmation uses the verified bytes held in memory for up to five minutes. A new review replaces the previous one. Updates require the same repository and path and an unchanged installation. Use **My library** to undo or roll back.

Review the allowed tools, especially unrestricted Bash, and the list of files the scanner could not read. Inline commands, automatic command blocks and hooks need separate approval. The scanner refuses detected network or credential access in these commands and blocks suspicious patterns in folder text. It never executes commands. Static checks can miss indirect behavior, including commands that call another script. Read the source before approving.

Search for a task or enter an exact publisher such as `mattpocock` to bring its results to the top. Use `repo:obra/superpowers` to restrict results to a single repository. The index contains one representative per ranked bundle, so an identical copy in another repository may be absent. The app displays 30 results per page. When repository and path match a reviewed package, only the reviewed copy appears. A different revision with a later repository push date gets a source link on that card. This does not prove that the skill files changed. Other indexed entries with the same name expand under the highest-ranked matching source. Matching translations are grouped under the original. The index shows a separate Format check and explains the repository evidence used to order similar matches.

For a multiword task search, one reviewed result can move into the second position if its name, title and tags cover every search term and its BM25F score reaches 65% of the strongest match. Publisher searches, exact names and down-rated skills are excluded from this adjustment.

Released packages come from the checked library. The initial review-only shortlist comes from [issue 2](https://github.com/maxwellkonnaris/skill-library/issues/2). The short task descriptions, example prompts, topic mapping and dependency hints are editorial. Search matches names, titles, descriptions, tags and categories. A direct skill identifier comes first. A positive or negative rating adjusts a matching skill’s relevance by 25%, and saving it adds 15% of the original relevance. Unmatched skills stay out of the results. Interests and topics break ties. **For you** also hides exact names found during the current scan and entries you rated down. These rules are heuristics. They can miss paraphrases and cannot establish quality.

Under **Search GitHub**, enter a public owner/repository or explicitly send a topic to GitHub to find repositories. The public search considers the first 12 repositories and shows MIT or Apache-2.0 metadata matches. Choose one to inspect up to 20 skill files, prioritizing your local keywords. No personal access token is required. Network problems, GitHub rate limits and truncated trees can limit results. Scope and depth differ from the maintainers’ batch discovery job. Candidates are review-only. The app stores up to 200 additional entries. **Refresh shortlist** imports new candidates from the latest compatible GitHub Actions issue. **Check GitHub for updates** compares upstream revisions on main and shows the latest release. Installing a changed package requires a refreshed app bundle.

Open a skill and expand **Compare results** to log manually paired 1–5 ratings for the same task with and without the skill. Use the same model, context and evaluation criterion. Alternate run order across tasks. The app shows raw outcomes and the number of wins. Unblinded personal ratings are descriptive and cannot establish a general benefit. They do not change the catalog’s evidence of value or format check.

## Data and recovery

The desktop app binds to 127.0.0.1 on a random port and uses a random session address. Keep that address private. A local SQLite file at `~/.skill-finder/library.sqlite3` holds preferences, saved entries, ratings, comparisons and installation receipts. History lives beside each assistant’s skills directory under `.skill-finder-history`. Keep both when backing up. A failed batch attempts to reverse completed moves. If the process was killed during a change, check the history folder before retrying. No cloud sync, background GitHub queries, account or telemetry is required. External links and explicit GitHub operations use the network.

## Build and verify

The build verifies the release tag and SHA-256 in `app/index-source.json` against the downloaded or cached `app-index.json.gz`. It limits the download to 64 MiB and the unpacked index to 256 MiB, then embeds the verified compressed bytes in the HTML. The browser does not fetch an index.

With no cached copy and no network, the default build uses the labelled development sample in `app/index-sample.json`. Set `SKILL_FINDER_INDEX=sample` to force that build or `SKILL_FINDER_INDEX=full` to require the verified release. A checksum mismatch stops the build. To update the pin, verify the new release's `app-index.json.gz` against its `SHA256SUMS` and update both fields together.

From the repository root use Python 3.13 and Node.js 24. Activate an isolated Python environment first. On Windows set the PYTHON environment variable to python if needed.

```bash
python -m pip install -r app/requirements.txt
npm ci --prefix app
npm --prefix app run build
npm --prefix app test
python -m unittest discover -s tests
python -m unittest discover -s app
python app/desktop.py --smoke-test
python app/desktop.py
```

The smoke test uses a temporary home. Expect `OK: 18 skills, isolated install and rollback` for this snapshot. The build writes `app/build/Skill-Finder.html`. For browser regression tests, run `npx playwright install chromium` and `node browser.test.mjs` from app/. Alternatively set CHROME to a local Chromium executable. The optional BINARY environment variable tests a packaged launcher instead of the Python entry point.

For a release, run `npm --prefix app run build:release` and then `python app/package_desktop.py artifacts` to create a new native output directory. Both require the full pinned index. Packaging verifies the embedded data before creating the output directory. The optional Linux AppImage build takes `--runtime PATH` pointing to the [x86_64 runtime](https://github.com/AppImage/type2-runtime/releases/tag/continuous) and requires mksquashfs. The builder checks its SHA-256. If the continuous release changes, independently verify the replacement before updating the pin. The desktop workflow runs only when started manually. It checks the same universal disk image on Intel and Apple silicon, and tests live GitHub installs and undo in temporary homes on all four systems. Each job runs tests before uploading artifacts. Publishing, code signing and macOS notarization are separate steps.

Git tracks the source, package lock, editorial data, tests and build workflow. Build folders, dependencies and binaries are ignored. Generated packages belong in release assets. The app uses SQLite for local state, with no external data store or experiment service.
