import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { ranked } from "./src/search.ts";
const { rows } = JSON.parse(readFileSync("build/catalog.json", "utf8"));
const profile = { topics: "", interests: [], favorites: [], ratings: {} };
const fixture = JSON.parse(readFileSync("../tests/search_cases.json", "utf8"));
const sample = fixture.rows.map(({ name, description, score }, i) => ({
  id: String(i),
  name,
  desc: description,
  title: "",
  tags: "",
  cat: "",
  score,
}));
for (const { query, expected } of fixture.cases)
  test("index sample · " + query, () => {
    const names = ranked(sample, query, profile, [])
      .slice(0, 5)
      .map(({ s }) => s.name);
    assert(
      names.some((name) => new RegExp(expected).test(name)),
      names.join(", "),
    );
  });
test("literal skill name outranks natural language alternatives", () => {
  assert.equal(
    ranked(rows, "review-code", profile, [])[0].s.name,
    "review-code",
  );
  assert.equal(ranked(sample, "zqxvflorb", profile, []).length, 0);
});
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

test("publishers outrank mentions and repo: filters by exact source", () => {
  for (const [publisher, repo] of Object.entries(fixture.publishers)) {
    const direct = {
      ...rows[0],
      name: "guide",
      repo,
      id: repo + "/SKILL.md",
      indexed: true,
    };
    const mention = {
      ...direct,
      id: "mention",
      repo: "other/clinical-trial",
      desc: publisher,
      score: 100,
    };
    const search = (q) =>
      ranked([mention, direct], q, profile, []).map((r) => r.s.id);
    assert.equal(search(publisher.toUpperCase())[0], direct.id);
    assert.deepEqual(search("repo:" + repo), [direct.id]);
    assert.deepEqual(search("repo:missing/name"), []);
    assert.deepEqual(search("clinical trial"), []);
  }
});

test("ratings and saved skills can reorder close matches in typed searches", () => {
  const search = (changes) =>
    ranked(rows, "review", { ...profile, ...changes }, []).map(({ s }) => s.id);
  const initial = search({});
  const candidate = "peer-review";
  assert(initial.indexOf(candidate) > 0);
  assert.equal(search({ favorites: [candidate] })[0], candidate);
  assert.equal(search({ ratings: { [candidate]: 1 } })[0], candidate);
  assert.notEqual(search({ ratings: { [initial[0]]: -1 } })[0], initial[0]);
});

test("feedback cannot create relevance or override a clear match", () => {
  const p = {
    ...profile,
    favorites: ["statistical-analysis", "brainstorming"],
    ratings: {
      "statistical-power": -1,
      "statistical-analysis": 1,
      brainstorming: 1,
    },
  };
  const names = ranked(rows, "sample size", p, []).map(({ s }) => s.name);
  assert.equal(names[0], "statistical-power");
  assert(names.includes("statistical-analysis"));
  assert(!names.includes("brainstorming"));
});

test("statistics finds the whole study design category", () => {
  const hits = ranked(rows, "statistics", profile, []).map(({ s }) => s.name);
  const expected = rows.filter((s) => s.cat === "Statistics and study design");
  assert(expected.length > 0);
  for (const s of expected) assert(hits.includes(s.name), s.name);
});

test("brainstorm and brainstorming find the same skill", () => {
  const names = (q) => ranked(rows, q, profile, []).map(({ s }) => s.name);
  assert.equal(names("brainstorm")[0], "brainstorming");
  assert.deepEqual(names("brainstorm"), names("brainstorming"));
});
