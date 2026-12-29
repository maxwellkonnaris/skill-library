import { createRanker } from "../../scripts/ranking.mjs";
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
const { rank, words } = createRanker(rules);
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
  const documents = rows
    .filter(
      (s) =>
        !personal || (!installed.includes(s.name) && p.ratings[s.id] !== -1),
    )
    .map((s) => ({
      s,
      name: s.name,
      score: s.score,
      description: [s.desc, s.title, s.tags, s.cat].filter(Boolean).join(" "),
    }));
  return rank(documents, q)
    .map(({ row, match, hit, exact }) => {
      const s: Skill = row.s;
      const interests = p.interests.filter((t) => topics[t]?.includes(s.cat));
      const tags = words(
        s.tags + " " + s.name + " " + s.title + " " + s.desc + " " + s.cat,
      );
      const custom = customTopics.filter((w) => tags.includes(w));
      const votes = Math.sign(p.ratings[s.id] || 0);
      const favorite = p.favorites.includes(s.id);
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
        Number(b.exact) - Number(a.exact) ||
        b.relevance - a.relevance ||
        (b.s.score ?? 0) - (a.s.score ?? 0) ||
        b.preference - a.preference ||
        Number(!!a.s.candidate) - Number(!!b.s.candidate),
    );
}
