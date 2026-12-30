import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { ranked, reconcileSources } from "./src/search.ts";
const { rows } = JSON.parse(readFileSync("build/catalog.json", "utf8"));
const profile = { topics: "", interests: [], favorites: [], ratings: {} };
const example = (name, repo, desc = "") => ({
  id: repo + "/" + name + "/SKILL.md",
  name,
  repo,
  path: name + "/SKILL.md",
  desc,
  title: name,
  tags: "",
  cat: "",
  indexed: true,
  candidate: true,
  commit: "new",
  pushed: "2026-12-22",
  link: "https://github.com/" + repo,
});
test("outside evidence orders close matches without promoting a weak result", () => {
  const fake = { ...example("gibberish", "new/empty", "quasar blorb"), score: 100, value: 0 };
  const real = { ...example("observatory", "lab/real", "quasar spectra"), score: 1, value: 99 };
  const first = (q) => ranked([fake, real], q, profile, [])[0].s;
  assert.equal(first("quasar"), real);
  assert.equal(first("quasar blorb"), fake);
  assert.equal(first("gibberish"), fake);
  assert.equal(first("new/empty"), fake);
});
test("translated matches expand under their original in the same repository", () => {
  const src = example("guide", "a/repo");
  const translation = {
    ...example("leitfaden", "a/repo"),
    translation_of: src.path,
    path: "i18n/de/" + src.path,
  };
  const hits = ranked([translation, src], "leitfaden", profile, []);
  assert.equal(hits[0].s, src);
  assert.deepEqual(hits[0].versions, [translation]);
  assert.equal(ranked([translation], "leitfaden", profile, [])[0].s, translation);
});
test("translation families are reused per list without leaking filtered versions", () => {
  const src = example("guide", "a/repo");
  let reads = 0;
  const de = { ...example("leitfaden", src.repo), path: "i18n/de/" + src.path,
    get translation_of() { reads++; return src.path; } };
  const list = [src, de];
  assert.deepEqual(ranked(list, "guide", profile, [])[0].versions, [de]);
  const built = reads;
  assert(built > 0);
  assert.equal(ranked(list, "leitfaden", profile, [])[0].s, src);
  assert.equal(ranked(list, "leitfaden", profile, ["guide"], true)[0].s, de);
  const hidden = { ...profile, ratings: { [de.id]: -1 } };
  assert.deepEqual(ranked(list, "guide", hidden, [], true)[0].versions, []);
  assert.deepEqual(ranked(list, "repo:a/repo", profile, [])[0].versions, [de]);
  assert.equal(reads, built);
  assert.equal(ranked([de], "leitfaden", profile, [])[0].s, de);
  assert(reads > built);
});
test("reviewed sources replace exact index paths, regardless of name or repository case", () => {
  const source = example("guide", "Owner/project");
  const reviewed = {
    ...source,
    id: "guide",
    name: "renamed",
    indexed: false,
    candidate: false,
    commit: "old",
    pushed: "2026-12-01",
    link: "checked",
  };
  const other = { ...source, path: "Guide/SKILL.md" };
  const merged = reconcileSources(
    [reviewed],
    [{ ...source, repo: "owner/PROJECT" }, other],
  );
  assert.deepEqual(merged.indexed, [other]);
  assert.equal(merged.rows[0].newerRevision.link, source.link);
  assert.equal(merged.rows[0].link, "checked");
  for (const patch of [
    { commit: "old" },
    { pushed: "2026-11-30" },
    { pushed: "" },
  ]) {
    const result = reconcileSources([reviewed], [{ ...source, ...patch }]);
    assert.equal(result.indexed.length, 0);
    assert.equal(result.rows[0].newerRevision, undefined);
  }
});
test("shortlist and index share one result per source, with other versions available", () => {
  for (const name of [
    "experimental-design",
    "bgpt-paper-search",
    "venue-templates",
  ]) {
    const pick = rows.find((s) => s.id === "pick:" + name);
    const path = pick.path + "/SKILL.md";
    const source = {
      ...example(name, pick.repo.toLowerCase(), "uniquepinnedterm"),
      path,
      id: pick.repo + "/" + path,
    };
    const other = example(name, "other/repo");
    const merged = reconcileSources([pick], [source, other]);
    const all = [...merged.rows, ...merged.indexed];
    for (const q of ["", name]) {
      const hits = ranked(all, q, profile, []);
      assert.equal(hits.length, 1);
      assert.deepEqual(
        [hits[0].s, ...hits[0].versions].map((s) => s.id).sort(),
        [pick.id, other.id].sort(),
      );
    }
    assert.equal(ranked(all, "uniquepinnedterm", profile, [])[0].s, source);
    assert.equal(
      ranked(merged.indexed, "repo:" + pick.repo, profile, [])[0].s,
      source,
    );
  }
});
test("index groups follow rank and filters while reviewed cards stay separate", () => {
  const reviewed = rows.find((s) => s.name === "brainstorming");
  const a = example("brainstorming", "a/one");
  const b = example("Brainstorming", "b/two");
  const results = ranked([a, reviewed, b], "b/two", profile, []);
  assert.deepEqual(
    results.map((x) => x.s),
    [b],
  );
  const all = ranked([a, reviewed, b], "", profile, []);
  assert.equal(all.length, 2);
  assert.deepEqual(all.find((x) => x.s === reviewed).versions, []);
  assert.deepEqual(all.find((x) => x.s === a).versions, [b]);
  assert.deepEqual(ranked([a, b], "repo:b/two", profile, [])[0].versions, []);
});
test("only strong reviewed matches can move into the first row", () => {
  const competition = Array.from({ length: 40 }, (_, i) =>
    example("systematic-review-" + i, "lab/analysis", "systematic review"),
  );
  const clear = {
    ...rows[0],
    name: "literature-review",
    title: "Literature",
    desc: "Systematic review",
    tags: "systematic review",
  };
  const weak = {
    ...clear,
    name: "review",
    title: "review",
    desc: "systematic",
    tags: "",
  };
  const search = (skill) =>
    ranked([...competition, skill], "systematic review", profile, []).findIndex(
      (x) => x.s === skill,
    );
  assert.equal(search(clear), 1);
  assert(search(weak) > 2);
  assert(search({ ...clear, desc: "unrelated ".repeat(500) }) > 2);
});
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
