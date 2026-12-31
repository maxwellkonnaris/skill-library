# Skill Finder

**Find a skill for your AI assistant, and check it before you use it.** A skill is a folder of instructions that Claude, Codex or Cursor can follow. Thousands are public, but they are scattered across GitHub and vary in quality, license and safety.

Skill Finder collects them, checks each one and lets you search them all in one place. It is free and runs on your computer.

![Animated example in seven steps. 1, start from a paper: Skill Finder reads a PDF on your computer, finds topics such as identification theory, Bayesian modeling, and rigor and reproducibility, and suggests skills to understand, evaluate, reproduce and analyze it. 2, collect and check public skills: of 36,344 files, 23,037 pass, 11,127 need review and 2,179 are set aside. 3, search by task: results for “16S amplicon analysis” and “review my manuscript” are marked reviewed or not reviewed. 4, look before you install: the version, files, license, text and commands of qiime2-amplicon are checked, and its script is listed to read first. 5, combine skills for a project: a bundle gives three skills a role each, names the decision you must make, and turns on and off for one project. 6, see how other teams use agents: a workflow diagram, and two studies that disagree on whether debating agents beat one agent. 7, keep it current: updates, undo, saved topics, trending repositories, comparisons and a check of your own folder.](docs/how-it-works.gif)

## Start here

**1. Add the `skill-finder` skill to your AI assistant.** You do this once.

- **Claude Code, Codex or Cursor:** paste this into the assistant, then start a new session. It needs Python on your computer.

  ```text
  Download https://github.com/maxwellkonnaris/skill-library/releases/latest/download/skill-finder.zip and unpack it into my personal skills folder.
  ```

- **Claude on the web or desktop:** download [skill-finder.zip](https://github.com/maxwellkonnaris/skill-library/releases/latest/download/skill-finder.zip) and [upload it to Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude).

**2. Ask in plain words.** For example: “What skills would help me reproduce this paper?” or “Is there a skill for sample size calculations?”

**3. Say yes to one you like.** Your assistant suggests one to three skills, checks the exact version and shows you what it found. It installs a skill only after you agree. In Claude on the web, it gives you a file to add yourself.

**4. Change your mind?** Say “undo that”.

**Want newer skills?** `skill-finder` looks for a newer list by itself, about once a day. To update `skill-finder` itself, download it again.

## Other ways to use it

| To | Use |
| --- | --- |
| Browse every indexed skill in your browser | [The catalog](https://github.com/maxwellkonnaris/skill-library/releases/download/catalog-20261231-52912732796-1/Skill-Catalog.html) |
| Match skills to a PDF without sharing it with an AI service | [The app](https://github.com/maxwellkonnaris/skill-library/releases/tag/finder-v0.2.0), and [how it works](app/README.md#start-from-a-paper) |
| Get the 18 reviewed skills | [The latest skills release](https://github.com/maxwellkonnaris/skill-library/releases/latest), and [how to add them](docs/reviewed-skills.md) |
| Turn a set of skills on for one project | [Project bundles](docs/bundles.md) |
| Search the catalog from a terminal | [The command line](docs/catalog.md) |

The app is unsigned, so Windows and macOS may warn you.

## What the labels mean

- **Reviewed:** chosen for this library. There are [18](CATALOG.md).
- **Ranked:** passed the automatic checks. This does not mean it works well or is safe.
- **Needs review:** the license is unclear or a file is missing.
- **Set aside:** suspicious text, a broken header or an archived repository.

Read a skill and its scripts before you use it.

## Learn more

[Search and update the catalog](docs/catalog.md) · [Combine skills into a project bundle](docs/bundles.md) · [Workflows, papers and trending repositories](docs/research.md) · [Add skills and run your own copy](docs/maintaining.md) · [App guide](app/README.md)

The code is [MIT licensed](LICENSE). Each skill keeps [its own license](docs/licensing.md).
