import { gunzipSync, unzipSync, zipSync, strFromU8 } from "fflate";
import { reconcileSources, type Skill, type Profile } from "./search.ts";
export type Item = {
  name: string;
  source?: { repo: string; path: string; revision: string } | null;
  status: string;
  undo: boolean;
  previous: boolean;
};
export type Inventory = {
  agent: string;
  folder: string;
  items: Item[];
  missing?: { name: string; receipt: number; source: Item["source"] }[];
};
const embedded = JSON.parse(
  document.getElementById("catalog")!.textContent!,
) as {
  rows: Skill[];
  index: { date: string; sample: boolean; gzip: string };
  date: string;
  credits: string;
  source: string;
  packages: Record<string, string>;
};
type IndexRow = Pick<
  Skill,
  "name" | "repo" | "license" | "score" | "stars" | "pushed" | "scripts" |
  "value" | "value_reasons" | "translation_of" | "header_license" | "license_review"
> & {
  path: string;
  description: string;
  category: string;
  revision: string;
  requirements: string;
};
const indexBytes = Uint8Array.from(atob(embedded.index.gzip), (c) =>
  c.charCodeAt(0),
);
const indexRows: Skill[] = JSON.parse(
  strFromU8(gunzipSync(indexBytes)),
).rows.map((r: IndexRow) => ({
  id: r.repo + "/" + r.path,
  indexed: true,
  candidate: true,
  name: r.name,
  title: r.name,
  desc: r.description,
  cat: r.category,
  repo: r.repo,
  path: r.path,
  commit: r.revision,
  license: r.license,
  header_license: r.header_license,
  license_review: r.license_review,
  link:
    "https://github.com/" +
    r.repo.split("/").map(encodeURIComponent).join("/") +
    "/blob/" +
    encodeURIComponent(r.revision) +
    "/" +
    r.path.split("/").map(encodeURIComponent).join("/"),
  needs: r.requirements,
  scripts: r.scripts,
  pushed: r.pushed,
  stars: r.stars,
  score: r.score,
  value: r.value,
  value_reasons: r.value_reasons,
  translation_of: r.translation_of,
  tags: "",
  prompt: "",
  flags: [],
}));
const sources = reconcileSources(embedded.rows, indexRows);
export const data = { ...embedded, rows: sources.rows };
export const indexed = sources.indexed;
export const desktop =
  location.protocol === "http:" &&
  location.hostname === "127.0.0.1" &&
  /^\/[\w-]{43}\/$/.test(location.pathname);
export const targets: Record<string, string> = {
  Codex: "~/.agents/skills",
  "Claude Code": "~/.claude/skills",
  Cursor: "~/.cursor/skills",
};
export const agents = [...Object.keys(targets), "Claude", "Other"];
export const defaults: Profile = {
  agent: "Codex",
  interests: [],
  favorites: [],
  topics: "",
  ratings: {},
  groups: {},
  trials: {},
  live: [],
  repos: [
    "anthropics/skills",
    "openai/skills",
    "K-Dense-AI/scientific-agent-skills",
    "mattpocock/skills",
    "obra/superpowers",
  ],
  ready: false,
};
export const sets: Record<string, string[]> = {
  "PhD researcher": [
    "literature-review",
    "citation-management",
    "hypothesis-generation",
    "statistical-power",
    "peer-review",
  ],
  "Software engineer": [
    "critical-code-reviewer",
    "test-driven-development",
    "systematic-debugging",
    "verification-before-completion",
  ],
  "Academic writer": [
    "literature-review",
    "citation-management",
    "peer-review",
  ],
  "Data scientist": [
    "statistical-analysis",
    "statistical-power",
    "hypothesis-generation",
  ],
  "Startup founder": [
    "grilling",
    "brainstorming",
    "hypothesis-generation",
    "writing-plans",
  ],
  "Project planning": ["grilling", "brainstorming", "writing-plans"],
};
export function safeLink(link: string) {
  try {
    const u = new URL(link);
    if (
      u.protocol === "https:" &&
      ["github.com", "www.biorxiv.org"].includes(u.hostname)
    )
      return u.href;
  } catch {}
  return undefined;
}
export async function api(op: string, body: Record<string, unknown> = {}) {
  if (!desktop)
    throw Error("Open the desktop edition to access local folders.");
  const res = await fetch("api", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-Finder": location.pathname.slice(1, -1),
    },
    body: JSON.stringify({ op, ...body }),
  });
  const d = await res.json();
  if (!res.ok)
    throw Error(d.error || "Reopen Skill Finder to start a new session.");
  return d.value;
}
export async function load() {
  try {
    return {
      ...defaults,
      ...(desktop
        ? await api("load")
        : JSON.parse(localStorage.getItem("skillfinder-01") || "null")),
    } as Profile;
  } catch {
    return { ...defaults };
  }
}
let queue = Promise.resolve();
export function persist(profile: Profile) {
  queue = queue
    .catch(() => {})
    .then(async () => {
      if (desktop) await api("save", { profile });
      else localStorage.setItem("skillfinder-01", JSON.stringify(profile));
    });
  return queue;
}
function bytes(name: string) {
  if (!Object.hasOwn(data.packages, name))
    throw Error("Only bundled packages can be exported.");
  return Uint8Array.from(atob(data.packages[name]), (c) => c.charCodeAt(0));
}
export function viewFiles(name: string) {
  const zip = unzipSync(bytes(name));
  return Object.fromEntries(
    Object.entries(zip).map(([k, v]) => [
      k.substring(name.length + 1),
      () => strFromU8(v),
    ]),
  );
}
export function download(
  names: string[],
  ext: string = "zip",
  label = "skills",
) {
  let payload: Uint8Array;
  if (names.length === 1) payload = bytes(names[0]);
  else {
    const files: Record<string, Uint8Array> = {};
    for (const n of names) Object.assign(files, unzipSync(bytes(n)));
    payload = zipSync(files);
  }
  const url = URL.createObjectURL(
    new Blob([new Uint8Array(payload)], { type: "application/zip" }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download =
    (names.length === 1 ? names[0] : label.replace(/[^a-zA-Z0-9-]+/g, "-")) +
    "." +
    ext;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}
