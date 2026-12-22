import { chromium } from "@playwright/test";
import { spawn } from "node:child_process";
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
  await page.goto(pathToFileURL(resolve("build/Skill-Finder.html")).href);
  await page.waitForSelector("article");
  assert.equal(await page.locator("article").count(), 30);
  await click("Released");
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
  await page.goto(url);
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
