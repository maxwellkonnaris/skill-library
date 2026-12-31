import { chromium } from "@playwright/test";
import { checkPaper } from "./paper-browser.mjs";
import { execFileSync, spawn } from "node:child_process";
import { setTimeout as delay } from "node:timers/promises";
import { readFileSync, mkdtempSync, existsSync } from "node:fs";
import { tmpdir } from "node:os";
import { resolve, join } from "node:path";
import { pathToFileURL } from "node:url";

import assert from "node:assert/strict";
import { unzipSync } from "fflate";
const browser = await chromium.launch({
  executablePath: process.env.CHROME || undefined,
});
const home = mkdtempSync(join(tmpdir(), "finder-home-"));
const errors = [];
const page = await browser.newPage({ viewport: { width: 1350, height: 920 } });
page.on("pageerror", (e) => errors.push(e.message));
page.setDefaultTimeout(15000);
const click = (name) =>
  page.getByRole("button", { name, exact: true }).first().click();
const close = () => page.keyboard.press("Escape");
const query = (text) => page.getByRole("searchbox").fill(text);
let child;
try {
  await page.context().setOffline(true);
  const fixture = JSON.parse(
    readFileSync("../tests/search_cases.json", "utf8"),
  );
  const indexPage = join(home, "index.html");
  execFileSync(
    process.env.PYTHON || "python",
    [
      "-c",
      `
import base64, gzip, json, sys
from pathlib import Path
sys.path.insert(0, "../scripts")
from catalog import bundles, catalog_page, database, snapshot
rows = json.load(sys.stdin)
skills = [dict(r, id=str(i), status="ranked", repo=r.get("repo","sample"), category=r.get("category","Other"), license="MIT",
               stars=0, first_seen="", benchmark=[], source="") for i,r in enumerate(rows)]
summary = dict(generated="2026-12-22",status={},pending=123,paths=len(rows),ranked_distinct=len(rows),
               inspected=1,assessed=len(rows),repositories=1,queued=0,repository_errors=0,benchmarked=0)
data = snapshot(database(":memory:"))
data["summary"].update(summary)
bundle = gzip.compress(json.dumps(dict(data, skills=skills, kit=bundles.kit())).encode())
Path(sys.argv[1]).write_text(catalog_page(base64.b64encode(bundle).decode()),encoding="utf8")
`,
      indexPage,
    ],
    {
      input: JSON.stringify([
        ...fixture.rows,
        { name: "gibberish", description: "quasar blorb", score: 100, value: 0,
          header_license: "<img src=x>", license_review: true },
        { name: "observatory", description: "quasar spectra", score: 1, value: 80,
          header_license: "BSD-3-Clause",
          value_reasons: "Repository in 3 curated lists", path: "sky/SKILL.md" },
        { name: "sternwarte", description: "sterne", path: "i18n/de/sky/SKILL.md",
          translation_of: "sky/SKILL.md", category: "Astronomy", score: 40, value: 80 },
        {
          name: "mention",
          description: Object.keys(fixture.publishers).join(" "),
          repo: "other/clinical-trial",
          score: 100,
        },
        ...Object.values(fixture.publishers).map((repo) => ({
          repo,
          name: "brainstorming",
          description: "Generate ideas",
          score: 1,
        })),
      ]),
    },
  );
  await page.goto(pathToFileURL(indexPage).href);
  await page.waitForSelector("#rows article");
  assert.match(await page.locator("#date").innerText(), /123 pending/);
  assert.equal(
    await page.locator("#nav button").first().innerText(),
    "Skill index",
  );
  assert.equal(
    await page.locator('#nav [aria-pressed="true"]').innerText(),
    "Skill index",
  );
  const headings = page.locator("#rows > article > div > h2");
  await query("quasar");
  assert.equal(await headings.first().innerText(), "observatory");
  assert.match(await page.locator("#rows").innerText(), /MIT in the repository, BSD-3-Clause in the skill/);
  assert.match(await page.locator("#rows").innerText(), /Can't be installed here: license needs review/);
  assert.equal(await page.locator("#rows img").count(), 0);
  await page.locator("#rows").getByText("Repository in 3 curated lists").waitFor();
  assert.match(await page.locator("#rows").innerText(), /Format check/);
  await query("sterne");
  assert.equal(await headings.first().innerText(), "observatory");
  await page.locator("#rows").getByText("1 other matching version").click();
  await page.locator("#rows article article").getByText("sternwarte").waitFor();
  await page.selectOption("#cat", "Astronomy");
  assert.deepEqual(await headings.allTextContents(), ["sternwarte"]);
  await page.selectOption("#cat", "");
  assert.deepEqual(await headings.allTextContents(), ["observatory"]);
  await page.check("#copies");
  assert.deepEqual(await headings.allTextContents(), ["sternwarte"]);
  await page.uncheck("#copies");
  assert.deepEqual(await headings.allTextContents(), ["observatory"]);
  await query("quasar blorb");
  assert.equal(await headings.first().innerText(), "gibberish");
  for (const { query: text, expected } of fixture.cases) {
    await query(text);
    const names = (await headings.allTextContents()).slice(0, 5);
    assert(
      names.some((name) => new RegExp(expected).test(name)),
      text + " · " + names.join(", "),
    );
  }
  await query("power-analysis");
  assert.equal(await headings.first().innerText(), "power-analysis");
  await page.getByText("1 other matching version", { exact: true }).click();
  await page.locator("#rows article article").getByText(/FPGA/).waitFor();
  await page.check("#copies");
  assert.equal(
    (await headings.allTextContents()).filter(
      (name) => name === "power-analysis",
    ).length,
    2,
  );
  await query("zqxvflorb");
  assert.equal(await headings.count(), 0);
  await page.uncheck("#copies");
  for (const [text, repo] of Object.entries(fixture.publishers)) {
    await query(text.toUpperCase());
    assert(
      (
        await page.locator("#rows > article .meta").first().innerText()
      ).startsWith(repo + " ·"),
    );
    await query(" REPO: " + repo.toUpperCase() + " ");
    assert.deepEqual(await headings.allTextContents(), ["brainstorming"]);
    assert(
      (await page.locator("#rows .meta").innerText()).startsWith(repo + " ·"),
    );
  }
  await query("repo:other");
  assert.equal(await headings.count(), 0);
  await query("brainstorm");
  assert.deepEqual(await headings.allTextContents(), ["brainstorming"]);
  await query("clinical trial");
  assert(!(await headings.allTextContents()).includes("mention"));
  console.log("Offline index search cases and expandable versions OK");
  const offlineURL = pathToFileURL(resolve("build/Skill-Finder.html")).href;
  await checkPaper(browser, offlineURL, false);
  await page.goto(offlineURL);
  await page.waitForSelector("article");
  assert.equal(await page.locator("article").count(), 30);
  await click("Next");
  await page.getByText(/^Page 2 of /).waitFor();
  await query("codebase-design");
  const unreviewed = "From the index, not reviewed";
  const design = page
    .locator("article")
    .filter({ hasText: "mattpocock/skills" })
    .filter({
      has: page.getByRole("button", { name: "codebase-design", exact: true }),
    });
  await design.getByText(unreviewed, { exact: true }).waitFor();
  await design.locator("h3 button").click();
  const dialog = page.locator("dialog");
  await dialog.getByText(unreviewed, { exact: true }).waitFor();
  await dialog.getByText(/Format check/).waitFor();
  await dialog.getByText(/requires the desktop edition/).waitFor();
  assert.match(
    await dialog.locator("a").getAttribute("href"),
    /^https:\/\/github\.com\/mattpocock\/skills\/blob\/[0-9a-f]{40}\/.*SKILL\.md$/,
  );
  assert.equal(
    await dialog
      .getByRole("button", { name: /Save ZIP|Save \.skill|Review install/ })
      .count(),
    0,
  );
  await close();
  await query("systematic review");
  await page
    .getByRole("button", { name: "Save literature-review", exact: true })
    .waitFor();
  assert(
    (await page.locator("article h3").allTextContents())
      .slice(0, 2)
      .includes("Review the literature"),
  );
  await query("brainstorming");
  const versions = page.locator("article").filter({
    has: page.locator("h3").getByText("brainstorming", { exact: true }),
  });
  await versions.locator("summary").click();
  assert.equal(await versions.count(), 1);
  assert.equal(
    await page
      .getByRole("button", { name: "Save brainstorming", exact: true })
      .count(),
    1,
  );
  const alternative = versions.locator(".versions button").first();
  const altRepo = await alternative.locator("b").innerText();
  await alternative.click();
  await dialog.getByText(unreviewed, { exact: true }).waitFor();
  assert.equal((await dialog.locator("a").innerText()).trim(), altRepo);
  await close();
  await click("Index");
  await query("repo:OBRA/SUPERPOWERS");
  await page
    .locator("article")
    .getByRole("button", { name: "dispatching-parallel-agents", exact: true })
    .waitFor();
  assert.equal(await versions.count(), 0);
  assert(
    (await page.locator("article .base small").allTextContents()).every(
      (r) => r === "obra/superpowers",
    ),
  );
  await query("");
  await click("Reviewed");
  await page
    .locator("article")
    .getByText("Reviewed", { exact: true })
    .first()
    .waitFor();
  assert.equal(await page.locator("article").count(), 18);
  console.log(
    "Paged offline app index, pinned source, publisher and review labels OK",
  );
  const expected = JSON.parse(readFileSync("build/packages.json"));
  for (let i = 0; i < 18; i++) {
    await page.locator("article h3 button").nth(i).click();
    const id = await page.locator("dialog code").first().innerText();
    for (const ext of ["ZIP", ".skill"]) {
      await page.waitForTimeout(150);
      const [download] = await Promise.all([
        page.waitForEvent("download"),
        click("Save " + ext),
      ]);
      assert(
        readFileSync(await download.path()).equals(
          Buffer.from(expected[id], "base64"),
        ),
      );
    }
    await close();
  }
  console.log("36 exports match packaged bytes");
  await click("Candidates");
  await page.locator("article h3 button").first().click();
  assert.equal(await page.locator("dialog").getByText("Save ZIP").count(), 0);
  await close();
  await click("All");
  await query("how many participants do I need?");
  await click("Save statistical-power");
  await page.reload();
  await click("Saved");
  assert.equal(await page.locator("article").count(), 1);
  await click("Estimate sample size");
  await page.locator("summary").filter({ hasText: "Compare results" }).click();
  await page.getByLabel("Task and criterion").fill("Describe the design");
  await click("Log pair");
  await page.getByText("Higher with the skill", { exact: false }).waitFor();
  await close();
  await click("Personalize");
  await click("Research");
  await click("Show my recommendations");
  await click("Collections");
  await click("New collection");
  await page.getByLabel("Collection name").fill("Test set");
  await page.getByLabel("grill-me", { exact: true }).check();
  await click("Save collection");
  const [dl] = await Promise.all([
    page.waitForEvent("download"),
    page
      .locator("section")
      .filter({ hasText: "Test set" })
      .getByText("Save ZIP")
      .click(),
  ]);
  const names = Object.keys(unzipSync(readFileSync(await dl.path())));
  assert(
    names.includes("grilling/SKILL.md") && names.includes("grill-me/SKILL.md"),
  );
  await click("Discover");
  for (const width of [320, 390, 768, 1024, 1440]) {
    await page.setViewportSize({ width, height: 850 });
    assert(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
      "overflow at " + width,
    );
  }
  console.log(
    "saved choices, paired ratings, collection dependency, five widths OK",
  );
  await page.context().setOffline(false);
  const session = join(home, "session.url");
  child = spawn(
    process.env.BINARY || process.env.PYTHON || "python3",
    [...(process.env.BINARY ? [] : ["desktop.py"]), "--no-browser"],
    {
      env: {
        ...process.env,
        HOME: home,
        USERPROFILE: home,
        FINDER_TEST_SESSION: session,
      },
      stdio: ["ignore", "pipe", "inherit"],
    },
  );
  let url = "";
  for (let i = 0; i < 600 && !url; i++) {
    if (child.exitCode !== null) throw Error("Desktop launcher exited early");
    if (existsSync(session)) url = readFileSync(session, "utf8").trim();
    if (!url) await delay(100);
  }
  assert(
    url.startsWith("http://127.0.0.1:"),
    "Local launcher did not start in 60 seconds",
  );
  const res = await fetch(url + "api", { method: "POST", body: "{}" });
  assert.equal(res.status, 403);
  await checkPaper(browser, url, true);
  await page.goto(url);
  await click("Index");
  await query("brainstorming");
  await click("brainstorming");
  await dialog.getByText(unreviewed, { exact: true }).waitFor();
  assert(!(await dialog.locator("a").innerText()).includes("obra/superpowers"));
  assert.equal(
    await dialog
      .getByRole("button", { name: /install|Save ZIP|Save \.skill/i })
      .count(),
    0,
  );
  let checks = 0;
  const fakeReview = async (route) => {
    const body = route.request().postDataJSON();
    if (body.op !== "review-index") return route.continue();
    checks++;
    if (checks === 1)
      return route.fulfill({
        status: 400,
        json: { error: "notes/README: runs a PowerShell download" },
      });
    const [owner, project, ...path] = body.id.split("/");
    return route.fulfill({
      json: {
        value: {
          token: "preview-only",
          repo: owner + "/" + project,
          revision: "a".repeat(40),
          path: path.join("/"),
          license: "MIT",
          header_license: "BSD-3-Clause",
          files: ["SKILL.md", "helper.py", "LICENSE", "THIRD_PARTY_NOTICES.md"],
          notices: { "THIRD_PARTY_NOTICES.md": "Example attribution <upstream>" },
          scripts: ["helper.py"],
          warnings: [
            "helper.py makes network requests",
            "SKILL.md: allowed-tools pre-approves unrestricted Bash",
          ],
          commands: [
            { file: "SKILL.md", kind: "hook", command: "git status --short" },
          ],
          allowed_tools: ["Read", "Bash"],
          unscanned: ["logo.bin"],
        },
      },
    });
  };
  await page.route(url + "api", fakeReview);
  await click("Check files");
  await dialog
    .getByRole("alert")
    .getByText(/notes\/README/)
    .waitFor();
  await dialog
    .getByRole("link", { name: /Inspect the pinned source/ })
    .waitFor();
  assert.equal(
    await dialog.getByRole("button", { name: /confirm|override/i }).count(),
    0,
  );
  await close();
  await click("brainstorming");
  await click("Check files");
  await dialog.getByRole("button", { name: "Confirm install" }).waitFor();
  const confirmIndex = dialog.getByRole("button", { name: "Confirm install" });
  assert(await confirmIndex.isDisabled());
  await dialog.locator("summary", { hasText: "THIRD_PARTY_NOTICES.md" }).click();
  await dialog.getByText("Example attribution <upstream>", { exact: true }).waitFor();
  await dialog
    .getByRole("checkbox", { name: "I approve these automatic commands" })
    .check();
  assert(await confirmIndex.isDisabled());
  await dialog.getByText("Repository license: MIT. Skill header: BSD-3-Clause.").waitFor();
  await dialog.getByRole("checkbox", { name: "I understand the license difference" }).check();
  assert(await confirmIndex.isEnabled());
  const review = await dialog.innerText();
  for (const detail of [
    "a".repeat(40),
    "MIT",
    "SKILL.md",
    "helper.py",
    "LICENSE",
    "helper.py makes network requests",
    "git status --short",
    "Read, Bash",
    "Unrestricted Bash is pre-approved",
    "logo.bin",
    "does not prove this skill is safe",
  ])
    assert(review.includes(detail), detail);
  await page.unroute(url + "api", fakeReview);
  await close();
  await click("My library");
  await click("Scan installed skills");
  await page.getByText("0 installed", { exact: false }).waitFor();
  await click("Discover");
  await query("sample size");
  await click("Estimate sample size");
  await click("Review install");
  await click("Install 1 skill");
  const target = join(
    home,
    ".agents",
    "skills",
    "statistical-power",
    "SKILL.md",
  );
  await click("Undo install");
  assert(existsSync(target));
  await click("Confirm restore");
  await page.getByText("0 installed", { exact: false }).waitFor();
  assert(!existsSync(target));
  await click("Collections");
  await click("Review install");
  await click("Install 5 skills");
  await page.getByText("5 installed", { exact: false }).waitFor();
  await click("Quit Skill Finder");
  await page
    .locator("dialog")
    .getByRole("button", { name: "Quit Skill Finder" })
    .click();
  await page.getByText("Skill Finder closed.", { exact: false }).waitFor();
  for (let i = 0; i < 100 && child.exitCode === null; i++) await delay(100);
  assert.equal(child.exitCode, 0);
  assert.deepEqual(errors, []);
  console.log(
    "private session, scan, install, undo, collection installation and quit OK",
  );
} finally {
  if (child && child.exitCode === null) child.kill();
  await browser.close();
}
