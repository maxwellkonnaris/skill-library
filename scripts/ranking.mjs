// Shared by the offline catalog and the app. Mirror BM25F in ranking.py.
export function publisherQuery(query) {
  const text = query.trim().toLowerCase();
  const repoOnly = text.startsWith("repo:");
  const publisher = repoOnly ? text.slice(5).trim() : text;
  return {
    repoOnly,
    matches(repo) {
      const slug = repo.toLowerCase();
      return !!publisher && (publisher === slug || (!repoOnly && slug.startsWith(publisher + "/")));
    },
  };
}

export function withEvidence(match, value = 0) {
  return match * (1 + value * 0.0008);
}

/** @template {{repo?:string, path?:string, translation_of?:string|null}} T
 * @param {T[]} rows
 */
export function versionFamilies(rows) {
  const sources = new Map(rows.map((r) => [r.repo + "/" + r.path, r]));
  /** @type {Map<T, {row:T, versions:T[]}>} */
  const families = new Map();
  for (const r of rows) {
    if (!r.translation_of) continue;
    const original = sources.get(r.repo + "/" + r.translation_of);
    if (!original) continue;
    const group = families.get(original) || { row: original, versions: [] };
    group.versions.push(r);
    families.set(original, group);
    families.set(r, group);
  }
  return families;
}

export function createRanker({ stop, stems, phrases }) {
  const ignored = new Set(stop.split(" "));
  const normalize = (text) => (text.toLowerCase().match(/[\p{L}\p{N}]+/gu) || []).join(" ");
  function stem(word) {
    if (Object.hasOwn(stems, word)) return stems[word];
    if (word.length > 3 && word.endsWith("s") && !/(ss|us|is|ics)$/.test(word)) word = word.slice(0, -1);
    return Object.hasOwn(stems, word) ? stems[word] : word;
  }
  const tokens = (text) =>
    text
      .split(" ")
      .filter((w) => w && !ignored.has(w))
      .map(stem);
  function expand(text) {
    for (const [key, value] of Object.entries(phrases))
      text = text.replaceAll(" " + key + " ", " " + value + " ");
    return text;
  }
  /** @returns {string[]} */
  function words(text) {
    const parts = tokens(expand(" " + normalize(text) + " "));
    return [
      ...new Set(
        expand(" " + parts.join(" ") + " ")
          .split(" ")
          .filter(Boolean),
      ),
    ];
  }

  // Retain tokenized fields across keystrokes without modifying catalog rows.
  const cache = new WeakMap();
  function fields(row) {
    if (!cache.has(row)) {
      cache.set(row, { a: tokens(normalize(row.name)), b: tokens(normalize(row.description)) });
    }
    return cache.get(row);
  }
  /**
   * @template { {name:string, description:string, score?:number, value?:number} } T
   * @param {T[]} rows
   * @param {string} query
   * @returns {{row:T, exact:boolean, match:number, hit:string[]}[]}
   */
  function rank(rows, query) {
    const literal = query.trim().toLowerCase();
    if (!query.trim()) return rows.map((row) => ({ row, exact: false, match: 0, hit: [] }));
    if (!normalize(query)) return [];
    const terms = words(query),
      n = rows.length,
      df = new Map(),
      matches = [];
    let names = 0,
      descriptions = 0;
    for (const row of rows) {
      const { a, b } = fields(row);
      names += a.length;
      descriptions += b.length;
      const hit = terms.filter((t) => a.includes(t) || b.includes(t));
      for (const t of hit) df.set(t, (df.get(t) || 0) + 1);
      const exact = row.name.toLowerCase() === literal;
      if (hit.length || exact) matches.push({ row, exact, match: 0, hit });
    }
    for (const result of matches) {
      const { a, b } = fields(result.row);
      for (const term of result.hit) {
        const freq = df.get(term);
        const idf = Math.log1p((n - freq + 0.5) / (freq + 0.5));
        const tf =
          (4 * a.filter((w) => w === term).length) / (0.25 + (0.75 * a.length * n) / (names || 1)) +
          b.filter((w) => w === term).length / (0.25 + (0.75 * b.length * n) / (descriptions || 1));
        result.match += (idf * 2.2 * tf) / (1.2 + tf);
      }
    }
    return matches.sort(
      (x, y) =>
        Number(y.exact) - Number(x.exact) ||
        withEvidence(y.match, y.row.value) - withEvidence(x.match, x.row.value) ||
        (y.row.value ?? y.row.score ?? 0) - (x.row.value ?? x.row.score ?? 0),
    );
  }
  return { rank, words, prepare: fields };
}
