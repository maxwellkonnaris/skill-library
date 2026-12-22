import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { ranked } from "./src/search.ts";
const { rows } = JSON.parse(readFileSync("build/catalog.json", "utf8"));
const profile = { topics: "", interests: [], favorites: [], ratings: {} };
for (const [query, name] of Object.entries({
  "How many participants do I need?": "statistical-power",
  "review a manuscript": "peer-review",
  "review code": "critical-code-reviewer",
  "design an experiment": "experimental-design",
  "systematic review": "literature-review",
  "check citations": "citation-management",
  "review a pull request": "critical-code-reviewer",
  "debug a failure": "systematic-debugging",
  bibtex: "citation-management",
  "statistical analysis": "statistical-analysis",
  "generate hypotheses": "hypothesis-generation",
  "sample size": "statistical-power",
  "stress test a plan": "grilling",
  "write an implementation plan": "writing-plans",
}))
  test(query, () =>
    assert.equal(ranked(rows, query, profile, [])[0]?.s.name, name),
  );
test("feedback and scanned skills affect personal suggestions", () => {
  const p = {
    ...profile,
    interests: ["Data science"],
    ratings: { "statistical-power": -1 },
    favorites: ["hypothesis-generation"],
  };
  const picks = ranked(rows, "", p, ["statistical-analysis"], true);
  assert.equal(picks[0].s.name, "hypothesis-generation");
  assert(
    !picks.some(
      (x) =>
        x.s.name === "statistical-analysis" || x.s.name === "statistical-power",
    ),
  );
});
test("unrelated query has no match", () =>
  assert.equal(ranked(rows, "zzzz", profile, []).length, 0));
