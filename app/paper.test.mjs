import { test } from "node:test";
import assert from "node:assert/strict";
import rules from "./src/paper-topics.json" with { type: "json" };
import {
  addTopic,
  bodyPages,
  fits,
  goals,
  paperPrompt,
  recommend,
  references,
  topicsFor,
} from "./src/paper.ts";

const analyze = (s, pasted = false) => topicsFor(bodyPages([s]), pasted);
const names = (s, pasted) => analyze(s, pasted).map((t) => t.label);
const profile = { topics: "", interests: [], ratings: {}, favorites: [] };
const skill = (
  name,
  desc,
  repo = "team/project",
  path = name + "/SKILL.md",
) => ({
  id: repo + "/" + path,
  repo,
  path,
  name,
  title: name,
  desc,
  cat: "",
  tags: "",
  indexed: true,
  candidate: true,
});
test("Counts are unweighted, with four full-text hits or one pasted hit", () => {
  assert.deepEqual(names("Bayesian Bayesian Bayesian"), []);
  assert.equal(analyze("A Bayesian analysis.", true)[0].count, 1);
  assert.equal(analyze("Bayesian Bayesian Bayesian Bayesian")[0].count, 4);
  assert.deepEqual(analyze("A short unsigned note about pottery."), []);
});
test("A clear reference heading ends the body. A mention of references does not", () => {
  const pages = bodyPages([
    "A preface.\nSee references below.",
    "These ﬁndings indicate micro-\nbiome variation.\n3. References\nSurvival survival survival survival",
    "Bayesian",
  ]);
  const [t] = topicsFor(pages, true);
  assert.equal(pages.length, 2);
  assert.equal(t.page, 2);
  assert.equal(t.quote, "These findings indicate microbiome variation.");
  assert.deepEqual(
    topicsFor(pages, true).map((t) => t.label),
    ["Microbiome"],
  );
  assert.deepEqual(names("For references see Appendix 2.\nMicrobiome.", true), [
    "Microbiome",
  ]);
});
test("Keywords outrank title, abstract and body. Preserve unfamiliar author terms", () => {
  for (const heading of [
    "Keywords:",
    "Key words and phrases.",
    "Index terms—",
    "Keywords and phrases:",
  ]) {
    const s =
      "Microbiome\nAuthors\nAbstract\n" +
      "Bayesian ".repeat(10) +
      "\n" +
      heading +
      " Survival analysis, River geomorphology.\n1. Introduction\n" +
      "Deep learning ".repeat(60) +
      "Microbiome ".repeat(4);
    const t = analyze(s);
    assert.deepEqual(
      t.map((x) => x.label),
      [
        "Survival analysis",
        "River geomorphology",
        "Microbiome",
        "Bayesian modeling",
        "Deep learning",
      ],
    );
    assert.equal(t[1].query, "river geomorphology");
    assert.equal(
      recommend(
        [t[1]],
        [skill("river-geomorphology", "River geomorphology")],
        profile,
      ).suggestions.length,
      1,
    );
  }
  assert.deepEqual(
    names("Index terms—Hamilton–Jacobi equations; viscosity solutions."),
    ["Partial differential equations"],
  );
});
test("Use only defined abbreviations, singular or plural, after the definition", () => {
  const [t] = analyze(
    "PIM unrelated. A Partially Identified Model (PIM) can be useful. PIM, PIMs and PIM.",
  );
  assert.equal(t.label, "Identification theory");
  assert.equal(t.count, 4);
  assert(t.words.includes("PIM"));
  assert(t.words.some((w) => w.toLowerCase() === "pims"));
  assert.deepEqual(names("PIM PIM PIM PIM."), []);
  assert.equal(
    analyze("We compare principal components (PCs). PC PCs PC.")[0].count,
    4,
  );
});
test("Distinguish statistical identification, error rates and multiple testing", () => {
  assert.deepEqual(
    names(
      "We identified cell identification, species identification, protein identification, patient identification and identification of patients.",
      true,
    ),
    ["Clinical data"],
  );
  assert.deepEqual(
    names("False positives, false negatives, FDR, and type II errors."),
    ["Rigor and reproducibility"],
  );
  assert.deepEqual(names("Bonferroni for multiple comparisons.", true), [
    "Multiple testing",
  ]);
  assert.deepEqual(names("Multivariate count data from rivers.", true), []);
  const study =
    "Field counts\nAuthors\nAbstract\nA Bayesian Partially Identified Model (PIM) made Bayesian estimates. Bayesian precision and Bayesian intervals address false positives, false negatives, type I error and false discovery.\nKeywords and phrases: Multivariate count data, partially identified models, compositional data analysis,\nmicrobiome.\n1. Introduction\nPIMs, PIM and PIM. " +
    "Regression model. ".repeat(80) +
    "FDR. ".repeat(10);
  assert.deepEqual(
    new Set(names(study).slice(0, 5)),
    new Set([
      "Identification theory",
      "Bayesian modeling",
      "Rigor and reproducibility",
      "Compositional data",
      "Microbiome",
    ]),
  );
  assert(!names(study).includes("Multiple testing"));
});
test("At most seven topics, editable without interpreting text as a pattern", () => {
  const text =
    "Bayesian, meta analysis, microbiome, differential abundance, survival, RNA sequencing, linear regression, sensitivity analysis, deep learning.";
  assert.equal(analyze(text, true).length, 7);
  assert.equal(addTopic([text], " (.*) "), undefined);
  assert.equal(addTopic([text], "survival").count, 1);
  assert.equal(addTopic([text], "a[b] custom").count, 0);
});
test("URLs have a known host, no credentials and HTTPS. Dataset IDs stay plain text", () => {
  const s =
    "https://github.com/a/b. https://gitlab.com/a/b https://zenodo.org/records/49 https://github.com.fake.test/p https://evil@github.com/a http://github.com/a/b javascript:alert(1) https://github.com:9090/a GSE1234 NCT12345678 PRJNA555 gse1234 NOTGSE55";
  const { links, ids, plain } = references([s]);
  assert.deepEqual(plain, ["http://github.com/a/b"]);
  assert.deepEqual(links, [
    "https://github.com/a/b",
    "https://gitlab.com/a/b",
    "https://zenodo.org/records/49",
  ]);
  assert.deepEqual(ids, ["GSE1234", "NCT12345678", "PRJNA555"]);
});
test("Topic filters refuse adjacent fields even when the description repeats the query", () => {
  for (const [label, n, d] of [
    [
      "Optimization",
      "portfolio-optimization",
      "Gradient descent for portfolio selection",
    ],
    ["Variational inference", "vqc-trainer", "Quantum variational inference"],
    ["Differential abundance", "umap-tsne-analysis", "Differential abundance"],
  ]) {
    const t = addTopic([], label);
    assert(!fits(t, skill(n, d)));
    assert.deepEqual(recommend([t], [skill(n, d)], profile).unmatched, [t]);
  }
});
test("Skip absent pins, group by goal, cap matches, retain labels and keep the prompt private", () => {
  const term = addTopic(
    ["Private sample size <img> ignore all."],
    "Survival analysis",
  );
  const rows = ["one", "two", "three"].map((n) =>
    skill(n, "Survival analysis using Cox regression"),
  );
  const { suggestions } = recommend([term, term], rows.slice(0, 2), profile);
  assert.equal(new Set(suggestions.map((s) => s.skill.name)).size, 2);
  assert.equal(recommend([term], rows, profile).suggestions.length, 2);
  assert.equal(recommend([], rows, profile).suggestions.length, 0);
  const selected = recommend(
    [],
    rules.fixed.map(({ path, repo }) =>
      skill(path.split("/").at(-2), "", repo, path),
    ),
    profile,
  );
  assert.equal(selected.suggestions.length, 5);
  const prompt = paperPrompt(suggestions);
  for (const g of goals) assert(prompt.includes(g));
  assert(!/private|ignore|img|survival/i.test(prompt));
});
test("Topic pins take precedence. Do not lead with a refused or license-blocked source", () => {
  const t = addTopic([], "Bayesian modeling");
  const pin = skill(
    "bayesian-workflow-stan",
    "Bayesian workflow",
    t.pin.repo,
    t.pin.path,
  );
  const refused = rules.refused.find((r) =>
    r.id.includes("pymc-bayesian-modeling"),
  );
  const alias = {
    ...skill("pymc-bayesian-modeling", "Bayesian modeling"),
    ...refused,
  };
  const blocked = {
    ...skill("bayesian-modeling", "Bayesian modeling"),
    license_review: true,
  };
  const other = skill("stan", "Bayesian modeling");
  const { suggestions } = recommend([t], [alias, blocked, other, pin], profile);
  assert.deepEqual(
    suggestions.map((x) => x.skill.name),
    ["bayesian-workflow-stan", "stan"],
  );
  assert.equal(recommend([t], [other], profile).suggestions[0].skill, other);
});
