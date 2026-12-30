# Skill Finder

**Find a skill for your AI assistant, and check it before you use it.** A skill is a folder of instructions that Claude, Codex or Cursor can follow. Thousands are public, but they are scattered across GitHub and vary in quality, license and safety.

Skill Finder collects them, checks each one and lets you search them all in one place. It is free and runs on your computer.

![Animated example that follows a gut microbiome study through seven steps. 1, start with your research: tasks from designing the experiment to checking the citations are each matched to a real skill. 2, collect and check public skills: of 36,344 files, 23,037 pass, 11,127 need review and 2,179 are set aside. 3, search by task: results for “16S amplicon analysis” and “review my manuscript” are marked reviewed or not reviewed. 4, look before you install: the version, files, license, text and commands of qiime2-amplicon are checked, and its script is listed to read first. 5, combine skills for a project: a bundle gives three skills a role each, names the decision you must make, and turns on and off for one project. 6, see how other teams use agents: a workflow diagram, and two studies that disagree on whether debating agents beat one agent. 7, keep it current: updates, undo, saved topics, trending repositories, comparisons and a check of your own folder.](docs/how-it-works.gif)

## Try it

1. **[Download the catalog](https://github.com/maxwellkonnaris/skill-library/releases/download/catalog-20261230-52799580284-1/Skill-Catalog.html)** and open it in your browser. It works offline.
2. Describe your task, such as “review my manuscript”.
3. Open a result to see its source, license and checks.

## Choose a download

| To | Use |
| --- | --- |
| Search every indexed skill | [The catalog](https://github.com/maxwellkonnaris/skill-library/releases/tag/catalog-20261230-52799580284-1) |
| Get the 18 reviewed skills | [The latest skills release](https://github.com/maxwellkonnaris/skill-library/releases/latest), and [how to add them to your assistant](docs/reviewed-skills.md) |
| Install and undo skills in an app | [The desktop app](https://github.com/maxwellkonnaris/skill-library/releases/tag/finder-v0.1.0-rc.1), an unsigned prerelease |
| Turn a set of skills on for one project | [Project bundles](docs/bundles.md) |
| Search from a terminal or coding agent | [The command line](docs/catalog.md) |

The released app covers the reviewed skills. Installing from the full index, as shown above, needs a [build from source](app/README.md) until the next app release.

## What the labels mean

- **Reviewed:** chosen for this library. There are [18](CATALOG.md).
- **Ranked:** passed the automatic checks. This does not mean it works well or is safe.
- **Needs review:** the license is unclear or a file is missing.
- **Set aside:** suspicious text, a broken header or an archived repository.

Read a skill and its scripts before you use it.

## Learn more

[Search and update the catalog](docs/catalog.md) · [Combine skills into a project bundle](docs/bundles.md) · [Workflows, papers and trending repositories](docs/research.md) · [Add skills and run your own copy](docs/maintaining.md) · [App guide](app/README.md)

The code is [MIT licensed](LICENSE). Each skill keeps [its own license](docs/licensing.md).
