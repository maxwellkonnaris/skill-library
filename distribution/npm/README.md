# Skill Finder 0.1.0 RC 3

Search the full index and the 18 reviewed skills. In desktop mode, review and install eligible index skills and undo an installation. Index skills get automatic checks without manual review. Passing the checks does not prove a skill is safe. If the repository and skill name different licenses, read the source and review both before confirming the difference. This unsigned prerelease runs locally and has no npm runtime dependencies or install scripts.

## Quick start

With Node.js 20 or newer, run the published archive directly. No GitHub login is needed for this URL.

```sh
npx --yes https://github.com/maxwellkonnaris/skill-library/releases/download/finder-v0.1.0-rc.3/maxwellkonnaris-skill-finder-0.1.0-rc.3.tgz
```

With Python 3.12 or newer, the launcher opens a private local desktop session in your default browser. It includes the pure Python version of PyYAML. Select **Personalize** to choose an assistant, or try “How many participants do I need?” Quit with the power button. Without a compatible Python interpreter the launcher opens the bundled offline HTML. The offline edition supports search, ratings, collections and downloads. Local folder management and live GitHub discovery require desktop mode.

## GitHub Packages

The registry still has RC 1. Use the RC 3 release archive for full-index installs.

After [authenticating npm to GitHub Packages](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-npm-registry#authenticating-to-github-packages) with package read access, run

```sh
npm install --global --registry=https://npm.pkg.github.com @maxwellkonnaris/skill-finder@0.1.0-rc.1
skill-finder
```

Use `skill-finder --offline` to open the HTML edition, `--no-browser` to print the local address, or `--smoke-test` to verify launch without touching installed skills. The desktop smoke test performs an isolated install and rollback. The offline check verifies the catalog checksum.

[Usage and privacy](https://github.com/maxwellkonnaris/skill-library/blob/finder-v0.1.0-rc.3/app/README.md) · [Native applications and offline HTML](https://github.com/maxwellkonnaris/skill-library/releases/tag/finder-v0.1.0-rc.3)

The app is MIT licensed. Bundled skills retain their licenses, and the bundled PyYAML license is in scripts/yaml/LICENSE.
