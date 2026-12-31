// Run against a packaged launcher. No installed skill or command is executed.
import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { setTimeout as delay } from "node:timers/promises";

const home = mkdtempSync(join(tmpdir(), "finder-release-"));
const [current, previous] = process.argv.slice(2);
assert(current, "Pass the packaged binary or extracted npm launch.mjs");

async function session(file, label, test) {
  const sessionFile = join(home, label + ".url");
  const launcher = resolve(file);
  const npm = launcher.endsWith(".mjs");
  const child = spawn(
    npm ? process.execPath : launcher,
    [...(npm ? [launcher] : []), "--no-browser"],
    {
      env: {
        ...process.env,
        HOME: home,
        USERPROFILE: home,
        FINDER_TEST_SESSION: sessionFile,
      },
      stdio: ["ignore", "ignore", "inherit"],
    },
  );
  const exit = new Promise((done) => child.once("exit", done));
  try {
    let url = "";
    for (let i = 0; i < 900 && !url; i++) {
      assert.equal(child.exitCode, null, label + " stopped before serving");
      if (existsSync(sessionFile))
        url = readFileSync(sessionFile, "utf8").trim();
      if (!url) await delay(100);
    }
    assert.match(url, /^http:\/\/127\.0\.0\.1:\d+\/[\w-]+\/$/);
    assert(existsSync(join(home, ".skill-finder", "library.sqlite3")));
    const { origin, pathname } = new URL(url);
    async function request(op, fields = {}) {
      const response = await fetch(url + "api", {
        method: "POST",
        redirect: "error",
        headers: {
          Origin: origin,
          "X-Finder": pathname.split("/")[1],
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ op, ...fields }),
      });
      const result = await response.json();
      if (!response.ok) throw Error(op + " failed: " + result.error);
      return result.value;
    }
    try {
      await test(request);
    } finally {
      await request("quit");
    }
    assert.equal(await exit, 0);
  } finally {
    if (child.exitCode === null) child.kill();
  }
}

if (previous === "--upgrades") {
  const releases = {
    "0.1.0-rc.1":
      "1c8fcde03f5c8beeac6050cc9afaefd90cd6b65d440f41db05c2a9e64d3111e7",
    "0.1.0-rc.2":
      "8234103f554a7712a769cb1ed30feebf62ddb59cd9c4fb77d3b61cda7c8e4aff",
    "0.1.0-rc.3":
      "a35327363ea01d90a806054d4833afa2e137f3f182a7dac6205e083fd834123b",
    "0.1.0":
      "481512c103652fb208b45eeec83be1903053071c0cade14d112b6bc3bc6c29ed",
  };
  for (const [version, sha] of Object.entries(releases)) {
    const cwd = mkdtempSync(join(tmpdir(), "finder-archive-"));
    const url =
      "https://github.com/maxwellkonnaris/skill-library/releases/download/finder-v" +
      version +
      "/maxwellkonnaris-skill-finder-" +
      version +
      ".tgz";
    execFileSync("curl", ["-fsSL", "--retry", "3", url, "-o", "previous.tgz"], {
      cwd,
    });
    assert.equal(
      createHash("sha256")
        .update(readFileSync(join(cwd, "previous.tgz")))
        .digest("hex"),
      sha,
    );
    execFileSync("tar", ["xzf", "previous.tgz"], { cwd });
    execFileSync(
      process.execPath,
      [process.argv[1], current, join(cwd, "package", "launch.mjs")],
      { stdio: "inherit" },
    );
  }
} else if (previous) {
  const version = JSON.parse(
    readFileSync(join(dirname(previous), "package.json"), "utf8"),
  ).version;
  const args = { agent: "Codex", names: ["skill-finder"] };
  const folder = join(home, ".agents", "skills", "skill-finder");
  await session(previous, "previous", async (api) => {
    await api("install", args);
    assert(existsSync(join(folder, "SKILL.md")));
  });
  await session(current, "current", async (api) => {
    const { items } = await api("scan", args);
    assert.equal(items.length, 1);
    assert.equal(items[0].name, "skill-finder");
    assert.equal(items[0].undo, true);
    assert.deepEqual((await api("undo", args)).items, []);
    assert(!existsSync(folder));
    console.log(version, "installation listed in 0.2.0 and undone successfully");
  });
} else {
  await session(current, "live", async (api) => {
    for (const [repo, name] of [
      ["K-Dense-AI/scientific-agent-skills", "qiime2-amplicon"],
      ["K-Dense-AI/scientific-agent-skills", "scanpy"],
      ["KalarisLabs/research-agent-skills", "apa7"],
      ["awslabs/hcls-agent-skills", "claims-analytics"],
    ]) {
      const path = "skills/" + name + "/SKILL.md";
      for (const [agent, root] of [
        ["Claude Code", ".claude"],
        ["Codex", ".agents"],
        ["Cursor", ".cursor"],
      ]) {
        const folder = join(home, root, "skills", name);
        const review = () =>
          api("review-index", {
            agent,
            id: repo + "/" + path,
          });
        if (name === "scanpy") {
          const first = await review();
          assert.equal(first.license, "MIT");
          assert.equal(first.header_license, "BSD-3-Clause");
          await assert.rejects(
            api("install-index", {
              agent,
              token: first.token,
              confirmed: true,
            }),
            /Confirm the license difference separately/,
          );
          assert(!existsSync(folder));
          assert.deepEqual((await api("scan", { agent })).items, []);
          console.log(agent, name, "refused without license confirmation");
        }
        const report = await review();
        assert.equal(
          report.header_license,
          name === "scanpy" ? "BSD-3-Clause" : "",
        );
        assert.equal(report.name, name);
        assert.equal(report.repo, repo);
        assert.equal(report.path, path);
        assert.match(report.revision, /^[a-f0-9]{40}$/);
        assert(report.license && report.files.includes("SKILL.md"));
        if (name === "apa7") {
          assert(report.files.includes("LICENSES/MIT-upstream-a.txt"));
          assert(report.files.includes("LICENSES/MIT-upstream-b.txt"));
        }
        if (name === "claims-analytics") assert.equal(report.license, "MIT-0");
        assert.deepEqual(report.commands, []);
        assert(!existsSync(folder));
        await api("install-index", {
          agent,
          token: report.token,
          confirmed: true,
          licenseConfirmed: name === "scanpy",
        });
        const { items } = await api("scan", { agent });
        const source = { repo, path, revision: report.revision };
        assert.equal(items.length, 1);
        assert.deepEqual(items[0].source, source);
        assert.equal(items[0].status, "Installed from index");
        for (const file of report.files) assert(existsSync(join(folder, file)));
        if (name === "scanpy") {
          assert.match(
            readFileSync(join(folder, "SKILL.md"), "utf8"),
            /license:.*BSD-3-Clause/i,
          );
          assert.match(
            readFileSync(join(folder, "LICENSE"), "utf8"),
            /MIT License/i,
          );
        }
        assert.deepEqual(
          (await api("undo-index", { agent, name, source })).items,
          [],
        );
        assert(!existsSync(folder));
        console.log(
          agent,
          name,
          report.revision,
          report.files.length,
          "files reviewed, installed and undone",
        );
      }
    }
  });
}
