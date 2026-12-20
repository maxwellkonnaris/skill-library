# Skill sync — 2026-12-20

**Summary:** 17 unchanged, 1 local.

Review each changed skill's diff in this pull request before merging. Pay most attention to new or changed scripts.

| Skill | Status | Upstream | Notes |
|---|---|---|---|
| `brainstorming` | unchanged | [obra/superpowers](https://github.com/obra/superpowers/tree/HEAD/skills/brainstorming) | refers to files outside its folder: scripts/server.cjs → ../../..; scripts/server.cjs reads environment variables; scripts/server.cjs runs other programs |
| `citation-management` | unchanged | [K-Dense-AI/scientific-agent-skills](https://github.com/K-Dense-AI/scientific-agent-skills/tree/HEAD/skills/citation-management) | scripts/doi_to_bibtex.py makes network requests; scripts/extract_metadata.py makes network requests; scripts/extract_metadata.py reads environment variables; scripts/search_openalex.py makes network requests; scripts/search_openalex.py reads environment variables; scripts/search_pubmed.py makes network requests; scripts/search_pubmed.py reads environment variables; scripts/validate_citations.py makes network requests |
| `critical-code-reviewer` | unchanged | [posit-dev/skills](https://github.com/posit-dev/skills/tree/HEAD/posit-dev/critical-code-reviewer) | — |
| `grill-me` | unchanged | [mattpocock/skills](https://github.com/mattpocock/skills/tree/HEAD/skills/productivity/grill-me) | — |
| `grilling` | unchanged | [mattpocock/skills](https://github.com/mattpocock/skills/tree/HEAD/skills/productivity/grilling) | — |
| `hypothesis-generation` | unchanged | [K-Dense-AI/scientific-agent-skills](https://github.com/K-Dense-AI/scientific-agent-skills/tree/HEAD/skills/hypothesis-generation) | — |
| `literature-review` | unchanged | [K-Dense-AI/scientific-agent-skills](https://github.com/K-Dense-AI/scientific-agent-skills/tree/HEAD/skills/literature-review) | scripts/generate_pdf.py runs other programs; scripts/generate_schematic.py reads environment variables; scripts/generate_schematic.py runs other programs; scripts/generate_schematic_ai.py makes network requests; scripts/generate_schematic_ai.py reads environment variables; scripts/verify_citations.py makes network requests |
| `peer-review` | unchanged | [K-Dense-AI/scientific-agent-skills](https://github.com/K-Dense-AI/scientific-agent-skills/tree/HEAD/skills/peer-review) | — |
| `receiving-code-review` | unchanged | [obra/superpowers](https://github.com/obra/superpowers/tree/HEAD/skills/receiving-code-review) | — |
| `requesting-code-review` | unchanged | [obra/superpowers](https://github.com/obra/superpowers/tree/HEAD/skills/requesting-code-review) | — |
| `scientific-problem-selection` | unchanged | [anthropics/life-sciences](https://github.com/anthropics/life-sciences/tree/HEAD/scientific-problem-selection) | — |
| `statistical-analysis` | unchanged | [K-Dense-AI/scientific-agent-skills](https://github.com/K-Dense-AI/scientific-agent-skills/tree/HEAD/skills/statistical-analysis) | — |
| `statistical-power` | unchanged | [K-Dense-AI/scientific-agent-skills](https://github.com/K-Dense-AI/scientific-agent-skills/tree/HEAD/skills/statistical-power) | — |
| `systematic-debugging` | unchanged | [obra/superpowers](https://github.com/obra/superpowers/tree/HEAD/skills/systematic-debugging) | — |
| `test-driven-development` | unchanged | [obra/superpowers](https://github.com/obra/superpowers/tree/HEAD/skills/test-driven-development) | — |
| `verification-before-completion` | unchanged | [obra/superpowers](https://github.com/obra/superpowers/tree/HEAD/skills/verification-before-completion) | — |
| `writing-plans` | unchanged | [obra/superpowers](https://github.com/obra/superpowers/tree/HEAD/skills/writing-plans) | — |
| `skill-finder` | local | this repo | — |
