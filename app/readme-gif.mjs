// Draws docs/how-it-works.gif. Needs Chrome and ffmpeg: npm --prefix app run gif
import { chromium } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { mkdtempSync, statSync } from "node:fs";
import { tmpdir } from "node:os";
import { fileURLToPath } from "node:url";

const out = fileURLToPath(new URL("../docs/how-it-works.gif", import.meta.url));

function scene() {
  const C = { bg: "#102e42", mint: "#73ebd2", gold: "#fcce7a", soft: "#d3e6ef", dim: "#8fb0c0", line: "#4a6b7d", coral: "#f28b4b", card: "#17405a" };
  // Every number and result comes from the December 30, 2026 catalog.
  const TOPICS = [["Identification theory", 74], ["Microbiome", 44], ["Compositional data", 27], ["Bayesian modeling", 64], ["Rigor and reproducibility", 46]];
  const GOALS = [["Understand", "paper-card", "identification-theory"], ["Evaluate", "scientific-critical-thinking", "peer-review"], ["Reproduce", "review-paper-code", "reproducibility-check"], ["Analyze", "bayesian-workflow-stan", "microbiome-analysis"]];
  const GROUPS = [["23,037", "Pass the checks", "ranked and searchable", 230], ["11,127", "Need review", "unclear license or missing files", 111], ["2,179", "Set aside", "suspicious, broken or archived", 22]];
  const SEARCHES = [
    ["16S amplicon analysis", 206, 0.2, [["qiime2-amplicon", "K-Dense-AI", 0], ["alterlab-qiime2-amplicon", "AlterLab-IEU", 0], ["microbiome-analysis", "aicodedecode", 0]]],
    ["review my manuscript", 478, 2.9, [["peer-review", "K-Dense-AI", 1], ["peer-review-simulator", "a5c-ai", 0]]],
  ];
  const CHECKS = [["Exact version", "commit e4e38c1"], ["Files unchanged", "all 4 match their GitHub fingerprints"], ["License", "MIT, with the complete standard text"], ["Suspicious text", "none found"], ["Commands that run by themselves", "none found"], ["Read this script first", "amplicon_workflow.py runs other programs"]];
  const ROLES = [["Hypothesis lead", "hypothesis-generation", "Predictions that could", "turn out to be false"], ["Power analyst", "statistical-power", "Sample size under", "stated assumptions"], ["Design reviewer", "peer-review", "Confounding and", "measurement concerns"]];
  const STAGES = [["Literature review", "finds publications"], ["Experimentation", "plans and runs the analysis"], ["Report writing", "summarizes the findings"]];
  const TESTS = [["The authors’ test", "arithmetic", 81.8, "67.0", "81.8"], ["An independent test", "exam questions (MMLU)", 73, "76", "73"]];
  const MORE = [["Updates", "A new version waits", "until you confirm it."], ["Undo", "Take out a skill or bundle.", "Your other files stay."], ["Topics", "Save your research topics", "and see what is new."], ["Trending", "See which repositories", "are rising on GitHub."], ["Compare", "Put up to three research", "workflows side by side."], ["Your folder", "Check the skills you", "already have installed."]];
  const LIVE = "Real data, Dec 30, 2026";
  const HEAD = [
    ["Start from a paper", "Open a PDF. Skill Finder finds its topics and suggests skills for each goal.", "A skill is a folder of instructions that Claude, Codex or Cursor can follow.", "Real paper, real skills", 6.6],
    ["Collect and check public skills", "Skill Finder went through 723 public GitHub repositories and 36,344 skill files.", "It checks each license, looks for missing files and flags suspicious text.", LIVE, 5.4],
    ["Search by task", "Describe what you need in your own words.", "Results say whether a skill was reviewed for this library.", LIVE, 6.4],
    ["Look before you install", "The app downloads one skill, checks it again and shows what is inside.", "Passing does not prove a skill is safe, so read it first.", LIVE, 6],
    ["Combine skills for a project", "In a bundle, each skill has a role and an output, and you decide.", "Turn it on for one project, and off when you finish.", "Example project, real bundle", 6.8],
    ["See how other teams use agents", "Browse 1,527 workflow profiles, each linked to its source.", "Published results sit beside independent tests, which can disagree.", LIVE, 6.6],
    ["Keep it current", "Rebuild the catalog when you want newer skills.", "Nothing you installed changes until you say so.", "", 5.6],
  ];
  const DOTS = GROUPS.flatMap(([, , , n], s) => Array.from({ length: n }, (_, i) => [s, 62 + s * 392 + (i % 16) * 20, 352 + Math.floor(i / 16) * 20]));
  DOTS.forEach((d, i) => { const k = (i * 149) % DOTS.length; d.push(62 + (k % 33) * 33.6, 236 + Math.floor(k / 33) * 36); });
  const ease = (t, a, b) => { const x = Math.min(1, Math.max(0, (t - a) / (b - a))); return x * x * (3 - 2 * x); };
  const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;");
  const T = (x, y, s, fill = C.soft, size = 24, o = 1, bold = 0, end = 0) => `<text x="${x}" y="${y}" fill="${fill}" font-size="${size}" opacity="${o}" font-weight="${bold ? 700 : 400}" text-anchor="${end === 2 ? "middle" : end ? "end" : "start"}">${esc(s)}</text>`;
  const box = (x, y, w, h, stroke, o = 1, fill = "none") => `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="12" fill="${fill}" stroke="${stroke}" stroke-width="2" opacity="${o}"/>`;
  const rule = (y, o = 1) => `<path d="M48 ${y}H1152" stroke="${C.line}" opacity="${o}"/>`;
  const rule2 = (y, o) => `<path d="M780 ${y}H1152" stroke="${C.line}" opacity="${o}"/>`;
  const arrow = (x, y, w, o) => `<path d="M${x} ${y}h${w}m-9 -8l9 8l-9 8" fill="none" stroke="${C.gold}" stroke-width="3" opacity="${o}"/>`;
  const kinds = [C.mint, C.gold, C.coral];
  const draw = [
    (t) => {
      const lines = Array.from({ length: 14 }, (_, i) => {
        const y = 338 + i * 21, k = [1, 4, 7, 10, 13].indexOf(i), g = k < 0 ? 0 : ease(t, 0.9 + k * 0.3, 1.2 + k * 0.3);
        return `<rect x="76" y="${y}" width="${[244, 228, 250, 206, 240][i % 5]}" height="9" rx="4" fill="#c3d2da"/>` + (g ? `<rect x="${[96, 150, 84, 170, 120][k]}" y="${y - 4}" width="${110 * g}" height="17" rx="4" fill="${C.gold}"/>` : "");
      }).join("");
      return `<rect x="48" y="200" width="306" height="480" rx="10" fill="#f6fafb"/>` + T(76, 250, "Scale Reliant", C.bg, 27, 1, 1) + T(76, 284, "Inference", C.bg, 27, 1, 1) + lines +
        T(76, 664, "Stays on your computer", "#4a6b7d", 19) + arrow(370, 440, 40, ease(t, 1, 1.4)) +
        T(428, 222, "Topics found", C.gold, 23, ease(t, 0.9, 1.3), 1) +
        TOPICS.map(([a, n], i) => { const o = ease(t, 1.1 + i * 0.3, 1.4 + i * 0.3), y = 246 + i * 88; return box(428, y, 290, 72, C.mint, o, C.card) + T(446, y + 31, a, "white", 21, o, 1) + T(446, y + 58, n + " matches", C.soft, 19, o); }).join("") +
        arrow(730, 440, 36, ease(t, 2.7, 3.1)) +
        GOALS.map(([goal, ...skills], i) => { const o = ease(t, 2.9 + i * 0.4, 3.3 + i * 0.4), y = 222 + i * 118; return (i ? rule2(y - 32, o) : "") + T(780, y, goal, C.gold, 24, o, 1) + skills.map((k, j) => T(780, y + 34 + j * 32, k, C.mint, 23, o, 1)).join(""); }).join("");
    },
    (t) => DOTS.map(([s, X, Y, x, y], i) => { const k = ease(t, 1.4 + (i % 40) / 60, 2.4 + (i % 40) / 60); return `<circle cx="${x + (X - x) * k}" cy="${y + (Y - y) * k}" r="7" fill="${k > 0.5 ? kinds[s] : C.soft}" opacity="${ease(t, (x - 62) / 1400, 0.2 + (x - 62) / 1400)}"/>`; }).join("") +
      GROUPS.map(([n, a, b], s) => { const o = ease(t, 2.3 + s * 0.3, 2.8 + s * 0.3), x = 52 + s * 392; return T(x, 240, n, kinds[s], 42, o, 1) + T(x, 278, a, kinds[s], 25, o, 1) + T(x, 312, b, C.soft, 21, o); }).join("") +
      T(48, 706, "Each dot is about 100 files. Without copies, 21,409 different skills are ranked.", C.dim, 22, ease(t, 3.2, 3.7)),
    (t) => SEARCHES.map(([q, y, at, found]) => {
      const n = Math.round(q.length * Math.min(1, Math.max(0, (t - at) / 1.1)));
      return box(48, y, 1104, 58, C.mint, ease(t, at - 0.2, at), C.card) + T(74, y + 38, q.slice(0, n) + (n && n < q.length ? "|" : ""), "white", 26) +
        found.map(([a, b, ok], i) => { const o = ease(t, at + 1.3 + i * 0.25, at + 1.6 + i * 0.25), Y = y + 102 + i * 62; return T(74, Y, a, "white", 26, o, 1) + T(600, Y, b, C.soft, 24, o) + T(1152, Y, ok ? "Reviewed" : "Not reviewed", ok ? C.mint : C.gold, 23, o, ok, 1) + rule(Y + 22, o); }).join("");
    }).join(""),
    (t) => T(48, 232, "qiime2-amplicon", "white", 30, 1, 1) + T(1152, 232, "K-Dense-AI/scientific-agent-skills", C.dim, 22, 1, 0, 1) +
      CHECKS.map(([a, b], i) => {
        const o = ease(t, 0.4 + i * 0.42, 0.7 + i * 0.42), y = 294 + i * 60, last = i === 5, c = last ? C.gold : C.mint;
        return rule(y - 38) + (last ? `<circle cx="64" cy="${y - 8}" r="7" fill="${c}" opacity="${o}"/>` : `<path d="M54 ${y - 8}l7 8 14-16" fill="none" stroke="${c}" stroke-width="4" opacity="${o}"/>`) + T(100, y, a, c, 24, o, 1) + T(560, y, b, C.soft, 24, o);
      }).join("") +
      ["Claude Code", "Codex", "Cursor"].map((s, i) => { const o = ease(t, 3.2, 3.6), on = i === 0; return box(48 + i * 190, 650, 174, 52, on ? C.mint : C.line, o) + T(135 + i * 190, 684, s, on ? C.mint : C.soft, 22, o, on, 2); }).join("") +
      `<rect x="912" y="650" width="240" height="52" rx="12" fill="${C.mint}" opacity="${ease(t, 3.6, 4)}"/>` + T(1032, 684, t > 4.7 ? "Installed" : "Confirm install", C.bg, 23, ease(t, 3.6, 4), 1, 2),
    (t) => {
      const on = t > 3.4 && t < 5.4, k = ease(t, 3.3, 3.6) - ease(t, 5.3, 5.6), o = ease(t, 2.6, 3);
      return ROLES.map(([role, skill, a, b], i) => { const p = ease(t, 0.2 + i * 0.45, 0.6 + i * 0.45), x = 48 + i * 384; return box(x, 200, 336, 176, C.mint, p, C.card) + T(x + 22, 240, role, C.gold, 23, p, 1) + T(x + 22, 280, skill, "white", 25, p, 1) + T(x + 22, 322, a, C.soft, 22, p) + T(x + 22, 350, b, C.soft, 22, p) + (i ? arrow(x - 41, 288, 34, p) : ""); }).join("") +
        box(48, 406, 1104, 96, C.gold, ease(t, 1.8, 2.2)) + T(72, 444, "You decide", C.gold, 24, ease(t, 1.8, 2.2), 1) + T(72, 480, "Confirm the experimental unit, controls, blocking and effect range.", "white", 24, ease(t, 1.8, 2.2)) +
        T(48, 574, "Project: gut-study", "white", 26, o, 1) + T(48, 612, "Claude Code, Codex or Cursor", C.dim, 22, o) +
        `<g opacity="${o}"><rect x="520" y="552" width="92" height="48" rx="24" fill="${on ? C.mint : C.line}"/><circle cx="${544 + 44 * k}" cy="576" r="18" fill="${on ? C.bg : C.soft}"/></g>` +
        T(640, 584, on ? "On: 3 skills added to this project" : t >= 5.4 ? "Off: skills moved out, backup kept" : "Off", on ? C.mint : C.soft, 25, o, 1) +
        T(48, 690, "Nine bundles are ready to use, including literature review, replication and peer review.", C.dim, 22, o);
    },
    (t) => STAGES.map(([a, b], i) => { const o = ease(t, 0.2 + i * 0.4, 0.6 + i * 0.4), x = 48 + i * 384; return box(x, 232, 336, 100, C.mint, o, C.card) + T(x + 168, 274, a, "white", 25, o, 1, 2) + T(x + 168, 308, b, C.soft, 21, o, 0, 2) + (i ? arrow(x - 41, 282, 34, o) : ""); }).join("") +
      T(48, 214, "Agent Laboratory", C.gold, 23, 1, 1) + T(48, 396, "Do agents that debate beat one agent?", "white", 27, ease(t, 1.7, 2.1), 1) +
      TESTS.map(([a, b, debate, one, two], i) => {
        const at = 2.1 + i * 1.1, o = ease(t, at, at + 0.4), g = ease(t, at + 0.2, at + 0.9), x = 48 + i * 576, w = (v) => 3 * v * g;
        return T(x, 446, a, i ? C.gold : C.mint, 24, o, 1) + T(x, 478, b, C.dim, 21, o) +
          [["Debate", debate, two, C.mint], ["One agent", Number(one), one, C.soft]].map(([l, v, s, c], j) => T(x, 536 + j * 62, l, C.soft, 23, o) + `<rect x="${x + 130}" y="${508 + j * 62}" width="${w(v)}" height="40" rx="4" fill="${c}"/>` + T(x + 142 + w(v), 536 + j * 62, s + "%", c, 24, o, 1)).join("");
      }).join("") + T(48, 690, "Percent of answers that were correct. The two studies used different questions and settings.", C.dim, 22, ease(t, 3.6, 4)),
    (t) => MORE.map(([a, b, c], i) => { const o = ease(t, 0.2 + i * 0.3, 0.6 + i * 0.3), x = 48 + (i % 3) * 376, y = 206 + Math.floor(i / 3) * 186; return box(x, y, 352, 160, i % 2 ? C.mint : C.gold, o, C.card) + T(x + 24, y + 48, a, i % 2 ? C.mint : C.gold, 27, o, 1) + T(x + 24, y + 92, b, C.soft, 23, o) + T(x + 24, y + 124, c, C.soft, 23, o); }).join("") +
      T(600, 636, "Use it as a web page, a desktop app or from the terminal.", "white", 28, ease(t, 2.3, 2.8), 1, 2) + T(600, 684, "Free, and it runs on your computer.", C.mint, 25, ease(t, 2.7, 3.2), 0, 2),
  ];
  window.total = HEAD.reduce((a, h) => a + h[4], 0);
  window.show = (t) => {
    let i = 0;
    while (t >= HEAD[i][4] && i < HEAD.length - 1) t -= HEAD[i++][4];
    const [title, a, b, note] = HEAD[i];
    document.body.innerHTML = `<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="740" font-family="Inter, system-ui, sans-serif"><rect width="1200" height="740" fill="${C.bg}"/>` +
      T(48, 66, String(i + 1), C.gold, 40, 1, 1) + T(90, 66, title, "white", 40, 1, 1) + T(48, 116, a, C.soft, 25) + T(48, 154, b, C.soft, 25) +
      HEAD.map((_, k) => `<circle cx="${970 + k * 29}" cy="52" r="${k === i ? 8 : 6}" fill="${k === i ? C.gold : k < i ? C.mint : C.line}"/>`).join("") + T(1152, 88, note, C.dim, 18, 1, 0, 1) + draw[i](t) + "</svg>";
  };
}

const browser = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {});
const page = await browser.newPage({ viewport: { width: 1200, height: 740 } });
await page.setContent("<style>body{margin:0}</style>");
await page.evaluate(scene);
const dir = mkdtempSync(tmpdir() + "/skill-gif-"), fps = 20;
const frames = Math.round((await page.evaluate(() => window.total)) * fps);
for (let i = 0; i < frames; i++) {
  await page.evaluate((t) => window.show(t), i / fps);
  await page.screenshot({ path: `${dir}/${String(i).padStart(4, "0")}.png` });
}
await browser.close();
execFileSync("ffmpeg", ["-v", "error", "-y", "-framerate", String(fps), "-i", `${dir}/%04d.png`, "-vf", "split[a][b];[a]palettegen=max_colors=64:stats_mode=full[p];[b][p]paletteuse=dither=none:diff_mode=rectangle", out]);
console.log(out, (statSync(out).size / 1e6).toFixed(2) + " MB");
