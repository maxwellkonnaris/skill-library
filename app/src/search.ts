import { createRanker, publisherQuery } from "../../scripts/ranking.mjs";
import rules from "../../scripts/search_terms.json" with { type: "json" };

export type Skill = {
  id: string;
  name: string;
  title: string;
  desc: string;
  cat: string;
  tags: string;
  prompt: string;
  repo: string;
  link: string;
  license: string;
  needs?: string;
  scripts?: string[];
  flags: string[];
  candidate?: boolean;
  indexed?: boolean;
  path?: string;
  stars?: number;
  fit?: number;
  score?: number;
  lines?: number;
  pushed?: string;
  commit?: string;
  collectionStudy?: string;
  lists_repo?: string[];
  lists_skill?: string[];
  copies_found?: number;
  count?: number;
};
export type Trial = {
  task: string;
  plain: number;
  assisted: number;
  date: string;
};
export type Profile = {
  agent: string;
  interests: string[];
  topics: string;
  favorites: string[];
  ratings: Record<string, number>;
  groups: Record<string, string[]>;
  trials: Record<string, Trial[]>;
  live: Skill[];
  repos: string[];
  ready: boolean;
};
const { rank, words, prepare } = createRanker(rules);
type Document = { s: Skill; name: string; score?: number; description: string };
const documents = new WeakMap<Skill, Document>();
function documentFor(s: Skill) {
  let doc = documents.get(s);
  if (!doc) {
    doc = {
      s,
      name: s.name,
      score: s.score,
      description: s.indexed
        ? s.desc
        : [s.desc, s.title, s.tags, s.cat].filter(Boolean).join(" "),
    };
    documents.set(s, doc);
  }
  return doc;
}

// Fill the ranker's weak cache between paints instead of doing all tokenization on the first key.
export function prepareIndex(rows: Skill[]) {
  let offset = 0;
  function next() {
    const end = Math.min(offset + 250, rows.length);
    while (offset < end) prepare(documentFor(rows[offset++]));
    if (offset < rows.length) setTimeout(next, 0);
  }
  setTimeout(next, 0);
}
export const topics: Record<string, string[]> = {
  Research: [
    "Literature and citations",
    "Research strategy",
    "Statistics and study design",
  ],
  "Data science": ["Statistics and study design", "Biological interpretation"],
  Writing: ["Writing and review", "Literature and citations"],
  Software: ["Code review", "Planning and workflow"],
  Business: ["Research strategy", "Planning and workflow"],
  Finance: ["Statistics and study design"],
  Design: ["Planning and workflow"],
};
export const related: Record<string, string[]> = {
  "grill-me": ["grilling"],
  brainstorming: ["writing-plans"],
  "systematic-debugging": [
    "test-driven-development",
    "verification-before-completion",
  ],
};
export const notes: Record<string, string> = {
  "grill-me":
    "Requires grilling and an assistant that can call another skill. Use grilling directly for the full interview.",
  brainstorming:
    "Hands off to superpowers:writing-plans. Check that this name is available in your assistant.",
  "writing-plans":
    "Execution calls superpowers:executing-plans or superpowers:subagent-driven-development. Neither is bundled.",
  "systematic-debugging":
    "Refers to test-driven-development and verification-before-completion in Superpowers.",
  "skill-finder":
    "Recommends skills from a bundled snapshot. It cannot inspect your installed folders.",
};
export function ranked(
  rows: Skill[],
  q: string,
  p: Profile,
  installed: string[],
  personal = false,
) {
  const customTopics = words(p.topics);
  const { repoOnly, matches } = publisherQuery(q);
  const docs = rows
    .filter(
      (s) =>
        !personal || (!installed.includes(s.name) && p.ratings[s.id] !== -1),
    )
    .map(documentFor);
  const browsing = !q.trim();
  const publishers = new Set(
    browsing ? [] : docs.filter(({ s }) => matches(s.repo || "")),
  );
  const hits = repoOnly
    ? []
    : rank(docs, q).filter(({ row }) => !publishers.has(row));
  for (const row of publishers)
    hits.push({ row, exact: false, match: 0, hit: [] });
  const favorites = new Set(p.favorites);
  return hits
    .map(({ row, match, hit, exact }) => {
      const s: Skill = row.s;
      const interests = p.interests.filter((t) => topics[t]?.includes(s.cat));
      const tags = customTopics.length
        ? words(s.name + " " + row.description)
        : [];
      const custom = customTopics.filter((w) => tags.includes(w));
      const votes = Math.sign(p.ratings[s.id] || 0);
      const favorite = favorites.has(s.id);
      // Scale only existing matches. Even a saved, up-rated skill gets at most 40%.
      const relevance = match * (1 + 0.25 * votes + (favorite ? 0.15 : 0));
      const preference =
        interests.length * 3 +
        custom.length * 4 +
        votes * 6 +
        (favorite ? 2 : 0);
      const why = [
        ...hit,
        ...custom,
        ...interests,
        ...(votes > 0 ? ["Rated useful"] : []),
        ...(favorite ? ["Saved"] : []),
      ];
      return {
        s,
        publisher: publishers.has(row),
        match,
        relevance,
        exact,
        preference,
        known: installed.includes(s.name),
        why: [...new Set(why)],
      };
    })
    .sort(
      (a, b) =>
        Number(b.publisher) - Number(a.publisher) ||
        Number(b.exact) - Number(a.exact) ||
        b.relevance - a.relevance ||
        (browsing
          ? b.preference - a.preference ||
            Number(!!a.s.indexed) - Number(!!b.s.indexed)
          : 0) ||
        (b.s.score ?? 0) - (a.s.score ?? 0) ||
        b.preference - a.preference ||
        Number(!!a.s.candidate) - Number(!!b.s.candidate),
    );
}
