import { createRanker, publisherQuery, versionFamilies, withEvidence } from "../../scripts/ranking.mjs";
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
  header_license?: string;
  license_review?: boolean;
  needs?: string;
  scripts?: string[];
  flags: string[];
  commands?: { file: string; kind: string; command: string }[];
  allowed_tools?: string[];
  unscanned?: string[];
  candidate?: boolean;
  indexed?: boolean;
  shortlistIndexId?: string;
  path?: string;
  newerRevision?: { link: string; pushed: string };
  stars?: number;
  fit?: number;
  score?: number;
  value?: number;
  value_reasons?: string;
  translation_of?: string | null;
  lines?: number;
  pushed?: string;
  commit?: string;
  collectionStudy?: string;
  lists_repo?: string[];
  lists_skill?: string[];
  copies_found?: number;
  count?: number;
};
export function reconcileSources(packages: Skill[], index: Skill[]) {
  const source = (s: Skill) => s.repo.toLowerCase() + "/" + s.path;
  const localSources = new Map<string, Skill>();
  for (const s of packages) {
    if (!s.path) continue;
    // Shortlist paths identify folders, reviewed paths identify files.
    const key = source(s) + (s.candidate ? "/SKILL.md" : "");
    if (!s.candidate || !localSources.has(key)) localSources.set(key, s);
  }
  const updates = new Map<Skill, Skill>();
  const indexed = index.filter((s) => {
    const local = localSources.get(source(s));
    if (!local) return true;
    if (local.candidate) {
      updates.set(local, { ...local, shortlistIndexId: s.id });
      return true;
    }
    // Push dates describe the repository. The skill files may be identical.
    if (
      local.commit &&
      s.commit &&
      local.commit !== s.commit &&
      local.pushed &&
      s.pushed &&
      s.pushed > local.pushed
    ) {
      updates.set(local, {
        ...local,
        newerRevision: { link: s.link, pushed: s.pushed },
      });
    }
    return false;
  });
  return { rows: packages.map((s) => updates.get(s) || s), indexed };
}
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
type Document = { s: Skill; name: string; score?: number; value?: number; description: string };
const documents = new WeakMap<Skill, Document>();
function documentFor(s: Skill) {
  let doc = documents.get(s);
  if (!doc) {
    doc = {
      s,
      name: s.name,
      score: s.score,
      value: s.value,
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
const familyCache = new WeakMap<Skill[], Map<Skill, { row: Skill; versions: Skill[] }>>();

function familiesFor(rows: Skill[]) {
  let families = familyCache.get(rows);
  if (!families) {
    families = versionFamilies(rows.filter((s) => s.indexed));
    familyCache.set(rows, families);
  }
  return families;
}

export function ranked(
  rows: Skill[],
  q: string,
  p: Profile,
  installed: string[],
  personal = false,
) {
  const customTopics = words(p.topics);
  const { repoOnly, matches } = publisherQuery(q);
  const eligible = (s: Skill) =>
    !personal || (!installed.includes(s.name) && p.ratings[s.id] !== -1);
  const docs = (personal ? rows.filter(eligible) : rows).map(documentFor);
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
  const sorted = hits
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
      const relevance = withEvidence(match, s.value) * (1 + 0.25 * votes + (favorite ? 0.15 : 0));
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
        versions: [] as Skill[],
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
        (b.s.value ?? b.s.score ?? 0) - (a.s.value ?? a.s.score ?? 0) ||
        b.preference - a.preference ||
        Number(!!a.s.candidate) - Number(!!b.s.candidate),
    );
  // Group after filtering and ranking so the strongest matching source stays visible.
  // Keep the pinned result when only its text matches or the Index tab is active.
  const picks = new Set(
    sorted.flatMap(({ s }) => (s.shortlistIndexId ? [s.shortlistIndexId] : [])),
  );
  const byName = new Map<string, (typeof sorted)[number]>();
  const families = familiesFor(rows);
  const visible = (s: Skill) => eligible(s) && !picks.has(s.id);
  const seen = new Set<Skill>();
  const results = sorted.filter((hit) => {
    if (hit.s.indexed && picks.has(hit.s.id)) return false;
    if (!hit.s.indexed && !hit.s.shortlistIndexId) return true;
    const family = families.get(hit.s);
    if (family && visible(family.row)) {
      if (seen.has(family.row)) return false;
      seen.add(family.row);
      hit.s = family.row;
      hit.versions.push(...family.versions.filter(visible));
    }
    const name = hit.s.name.toLowerCase();
    const first = byName.get(name);
    if (!first) {
      byName.set(name, hit);
      return true;
    }
    first.versions.push(hit.s, ...hit.versions);
    return false;
  });
  // Reserve one first-row position only for a competitive, complete editorial match.
  // Exact names, direct publishers and the best search result keep their positions.
  const terms = words(q);
  if (
    terms.length >= 2 &&
    !publishers.size &&
    byName.size &&
    results.length > 1
  ) {
    const threshold = Math.max(...results.map((hit) => hit.match)) * 0.65;
    const reviewed = results.findIndex(({ s, match }) => {
      if (
        s.candidate ||
        s.indexed ||
        match < threshold ||
        p.ratings[s.id] === -1
      )
        return false;
      const cues = words([s.name, s.title, s.tags].join(" "));
      return terms.every((word) => cues.includes(word));
    });
    if (reviewed > 1 && !results[1].exact) {
      results.splice(1, 0, results.splice(reviewed, 1)[0]);
    }
  }
  return results;
}
