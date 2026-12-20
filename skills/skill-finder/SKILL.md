---
name: skill-finder
description: Recommends which skill in this personal skill library fits a task, using the library's catalog. Use when the user asks which skill to use, what skills they have, whether a skill exists for something, or how two skills differ.
---

# Skill finder

The catalog of every skill in this library is in [references/catalog.md](references/catalog.md). It lists each skill's name, category, one-line description, source and license. Read it before answering.

## Answer a "which skill?" question

1. Restate the task in one line: what the user wants to produce or decide.
2. Pick the one to three skills from the catalog whose descriptions match that task. Prefer the most specific match. When two skills are designed to work together (for example `grill-me` hands off to `grilling`, and `writing-plans` follows `brainstorming`), name them in the order to use them.
3. For each pick, give:
   - its name, in backticks;
   - one sentence on why it fits this task;
   - one example prompt the user could send to start it.
4. If nothing in the catalog fits, say so plainly. Suggest checking the latest "Skill candidates" issue in the library's GitHub repo, or writing a new skill with skill-creator.

## Answer a "what do I have?" question

List the catalog's categories with the skill names under each, one line per skill. Do not paste the whole catalog table.

## Rules

- Recommend only skills that appear in the catalog. Never invent a skill name.
- If a recommended skill is not active in this conversation, say that the user may need to add or turn it on first.
- Keep the answer short: the task line, the picks, and nothing else unless asked.
