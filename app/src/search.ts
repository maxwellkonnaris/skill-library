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
const stop = new Set(
  "an a I the in on write us for how why many what whose do i with me my of need help to please are want should is am we can could use at and you would like this that from about"
    .toLowerCase()
    .split(" "),
);
const norm = (text: string) =>
  text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
const synonyms: Record<string, string> = {
  experiments: "experiment",
  manuscripts: "manuscript",
  citing: "citations",
  participants: "participant",
  papers: "paper",
  bugs: "bug",
  studies: "study",
  reviewing: "review",
  reviewers: "reviewer",
  analyzing: "analyze",
  analyse: "analyze",
  references: "reference",
  tests: "test",
  sizes: "size",
  replicates: "replicate",
  subjects: "subject",
  samples: "sample",
  designing: "design",
  planning: "plan",
  analysing: "analyze",
};
function words(text: string) {
  return [
    ...new Set(
      norm(text)
        .split(" ")
        .filter((w) => w && !stop.has(w))
        .map((w) => synonyms[w] || w),
    ),
  ];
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
export function score(s: Skill, q: string, p: Profile, installed: string[]) {
  const query = words(q),
    tags = words(s.tags + " " + s.name + " " + s.title),
    other = words(s.desc + " " + s.cat);
  const hit = query.filter((w) => tags.includes(w) || other.includes(w));
  let match = hit.reduce((sum, w) => sum + (tags.includes(w) ? 5 : 1), 0);
  if (query.length && query.every((w) => tags.includes(w))) match += 12;
  if (
    q.trim() &&
    (q.trim().toLowerCase() === s.name || norm(s.title) === norm(q))
  )
    match += 50;
  if (query.length > 1 && norm(s.tags).includes(query.join(" "))) match += 6;
  if (
    query.length >= 2 &&
    hit.length === 1 &&
    [
      "design",
      "review",
      "research",
      "study",
      "data",
      "plan",
      "test",
      "paper",
    ].includes(hit[0])
  )
    match = 0;
  const interests = p.interests.filter((t) => topics[t]?.includes(s.cat));
  const custom = words(p.topics).filter(
    (w) => tags.includes(w) || other.includes(w),
  );
  const known = installed.includes(s.name);
  const votes = p.ratings[s.id] || 0;
  const preference =
    interests.length * 3 +
    custom.length * 4 +
    votes * 6 +
    (p.favorites.includes(s.id) ? 2 : 0);
  const why = [
    ...hit,
    ...custom,
    ...interests,
    ...(votes > 0 ? ["Rated useful"] : []),
    ...(p.favorites.includes(s.id) ? ["Saved"] : []),
  ];
  return { s, match, preference, known, why: [...new Set(why)] };
}
export function ranked(
  rows: Skill[],
  q: string,
  p: Profile,
  installed: string[],
  personal = false,
) {
  return rows
    .map((s) => score(s, q, p, installed))
    .filter(
      (x) =>
        (!q.trim() || x.match > 0) &&
        (!personal || (!x.known && p.ratings[x.s.id] !== -1)),
    )
    .sort(
      (a, b) =>
        b.match - a.match ||
        b.preference - a.preference ||
        Number(!!a.s.candidate) - Number(!!b.s.candidate),
    );
}
