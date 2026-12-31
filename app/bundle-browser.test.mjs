// Run with a catalog export, e.g. node bundle-browser.test.mjs ../snapshot/Skill-Catalog.html
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { fileURLToPath, pathToFileURL } from "node:url";
import { chromium } from "@playwright/test";
import { unzipSync } from "fflate";

const browser = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {});
try {
  const page = await browser.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("dialog", (d) => d.accept());
  await page.context().setOffline(true);
  await page.goto(pathToFileURL(process.argv[2]).href + "#studio");
  const tab = (name) => page.click('[data-tab="' + name + '"]');
  async function save(id) {
    const [download] = await Promise.all([page.waitForEvent("download"), page.click("#" + id)]);
    const chunks = [];
    for await (const chunk of await download.createReadStream()) chunks.push(chunk);
    return Buffer.concat(chunks);
  }
  await page.waitForSelector("#options input");
  assert(await page.isDisabled("#downloadZip"));
  await page.fill("#filterSkills", "citation");
  await page.check('#options input[value="citation-management"]');
  await page.fill("#bundleName", "my-study");
  await page.fill("#objective", "Check my analysis");
  await page.fill("#checkpoint", "Review before reporting");
  await page.fill("#steps input", "Claim reviewer");
  await page.fill("#steps textarea", "Verified citations");
  await page.selectOption("#preset", "replication");
  await page.getByLabel("Move statistical-analysis earlier").click();
  await page.locator("#selection button").filter({ hasText: "Remove" }).last().click();
  await tab("team");
  await page.selectOption("#taskChoice", "Peer review");
  const cards = page.locator("#rolesPlan .paper");
  await cards.nth(0).locator("input").uncheck();
  const external = cards.nth(1).locator("select");
  const hasLinks = (await external.locator("option").count()) > 1;
  if (hasLinks) await external.selectOption("0");
  const source = hasLinks ? await cards.nth(1).locator("a").getAttribute("href") : null;
  await page.click("#teamBundle");
  await page.selectOption("#assistant", "claude");
  const draft = await save("downloadPlan"),
    plan = JSON.parse(draft);
  assert.deepEqual(
    plan.skills.map((x) => x.name),
    ["statistical-analysis", "citation-management", "critical-code-reviewer", "peer-review"],
  );
  assert.equal(plan.id, "my-study");
  assert.equal(plan.workflow.steps[1].role, "Claim reviewer");
  assert.equal(plan.workflow.steps[1].output, "Verified citations");
  assert.equal(plan.workflow.checkpoint, "Review before reporting");
  if (hasLinks) assert.equal(plan.references[0].source, source);
  await page.click("#blank");
  await page.selectOption("#assistant", "codex");
  await page.setInputFiles("#importPlan", { name: "plan.json", mimeType: "application/json", buffer: draft });
  await page.waitForFunction(() => document.getElementById("bundleName").value === "my-study");
  assert.equal(await page.inputValue("#assistant"), "claude");
  const archive = await save("downloadZip");
  const zip = unzipSync(archive);
  assert.match(new TextDecoder().decode(zip["WORKFLOW.md"]), /--target claude/);
  execFileSync(process.env.PYTHON || "python", ["-c", `
import sys, tempfile
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from bundles import load
with tempfile.TemporaryDirectory() as root:
    path = Path(root) / "browser.zip"
    path.write_bytes(sys.stdin.buffer.read())
    load(path)
`, fileURLToPath(new URL("../scripts/", import.meta.url))], { input: archive });
  assert.deepEqual(JSON.parse(new TextDecoder().decode(zip["bundle.json"])), plan);
  assert.deepEqual(
    [
      ...new Set(
        Object.keys(zip)
          .filter((k) => k.startsWith("skills/"))
          .map((k) => k.split("/")[1]),
      ),
    ],
    plan.skills.map((s) => s.name),
  );
  await page.setViewportSize({ width: 390, height: 844 });
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390);
  await page.click("#blank");
  await tab("papers");
  await page.selectOption("#paperScope", "independent");
  await page.fill("#paperQ", "FunkSVD");
  const studies = JSON.parse(await save("paperSave"));
  assert.equal(studies.length, 1);
  assert.equal(studies[0].study.outcomes.execution_failures, 5);
  await page.locator("#paperRows summary").first().click();
  assert.match(await page.locator("#paperRows").innerText(), /\$42/);
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390);
  await page.locator("#paperRows button").filter({ hasText: "+ Compare" }).click();
  await tab("compare");
  assert.match(await page.innerText("#compareBox h2"), /AI Scientist/);
  assert.equal(JSON.parse(await save("downloadCompare")).length, 1);
  await tab("papers");
  await page.locator("#paperRows button").filter({ hasText: "Remove from comparison" }).click();
  await page.locator("#paperRows button").filter({ hasText: "Save reference" }).click();
  const saved = JSON.parse(await save("downloadPlan"));
  assert(saved.references[0].papers.some((p) => p.reference === studies[0].reference));
  await page.click("#blank");
  await tab("papers");
  await page.locator("#paperRows button").filter({ hasText: "Explore workflow" }).click();
  assert.match(await page.locator("#profile h2").innerText(), /AI Scientist/);
  await tab("explore");
  await page.getByText("Save to bundle", { exact: true }).click();
  assert(await page.isDisabled("#downloadZip"));
  assert.equal(JSON.parse(await save("downloadPlan")).format, "skill-finder/references-v1");
  if (process.argv.includes("--full")) {
    await tab("library");
    await page.fill("#q", "brainstorming");
    assert.equal(await page.locator("#rows > article h2").first().innerText(), "brainstorming");
    await page.locator("#rows summary").filter({ hasText: "other matching version" }).first().click();
    await page.locator("#rows details article h2").first().waitFor();
    await tab("trends");
    const repo = (await page.locator("#trendRows .repoLink").first().innerText()).split(" ")[0];
    await page.fill("#trendQuery", repo);
    assert((await page.innerText("#trendRows")).includes(repo));
  }
  await tab("feed");
  await page.fill("#interest", "brainstorming, replication");
  await page.click("#saveInterest");
  const feed = JSON.parse(await save("saveFeed"));
  assert.deepEqual(feed.topics, ["brainstorming", "replication"]);
  if (process.argv.includes("--full")) assert(feed.results[0].skills.length > 0);
  await page.reload();
  await page.waitForSelector("#options input", { state: "attached" });
  await tab("feed");
  assert.equal(await page.inputValue("#interest"), "brainstorming, replication");
  assert.deepEqual(errors, []);
  console.log("Custom workflow download and restore passed");
} finally {
  await browser.close();
}
