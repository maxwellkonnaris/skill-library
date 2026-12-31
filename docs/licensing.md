# Licensing and redistribution

The [MIT license](../LICENSE) covers the library's original code, documentation and local `skill-finder` skill. Each third-party skill keeps its own license and attribution. See the [catalog](../CATALOG.md) and the license files inside each folder. Retain these notices when redistributing copies.

Discovery lists candidates for review. Only skills accepted by sync and merged into `main` are packaged. The automated policy accepts the reviewed MIT, MIT-0, ISC and Apache-2.0 texts. It compares the full terms after whitespace normalization and allows the MIT copyright year and holder to vary. Other licenses can allow sharing but need a separate review here.

The installer and sync validate every license in the skill and its upstream parent directories. The nearest license applies. Missing, modified, unrecognized or conflicting terms and multiple licenses at one level block installation. For installs from the index, each file in a parent `LICENSES` directory must also pass the full-text check. These files count toward the download limits, appear in the review and are copied into the skill. Sync still refuses such directories. Third-party notices are included with the skill. Expand a notice in the install review to read it. When names collide, inherited copies receive a numeric suffix so the original files remain intact.

Sync includes inherited license and notice files in the content hash. A change of license type blocks an update and keeps the last accepted copy in place. Check `reports/sync-report.md` for the reason and review the source at the pinned revision before changing the policy. Check individual files for additional rights or restrictions that automated checks may miss.

Pull requests and pushes to `main` run the license checks. The release build independently checks the packaged files against `skills.lock.json` before writing archives. To check locally without updating the library or writing packages, run `python3 scripts/build_release.py --check` with PyYAML installed.
