#!/usr/bin/env node
import { spawnSync } from "node:child_process";
import { fileURLToPath, pathToFileURL } from "node:url";
import { readFileSync } from "node:fs";
import { createHash } from "node:crypto";

const args = process.argv.slice(2);
const here = (name) => fileURLToPath(new URL(name, import.meta.url));
const pkg = JSON.parse(readFileSync(here("package.json"), "utf8"));
const flags = [
  "--help",
  "--version",
  "--no-browser",
  "--offline",
  "--smoke-test",
];
if (args.some((a) => !flags.includes(a))) {
  console.error("Unknown option. Run skill-finder --help.");
  process.exit(2);
}
if (args.includes("--help")) {
  console.log(
    "Usage: skill-finder [--offline] [--no-browser] [--smoke-test] [--version]\nStarts the desktop app with Python 3.12+ or opens the offline catalog.\n--offline uses only the bundled HTML. --no-browser prints the local address.",
  );
  process.exit(0);
}
if (args.includes("--version")) {
  console.log(pkg.version);
  process.exit(0);
}
const html = here("app/build/Skill-Finder.html");
const bytes = readFileSync(html);
if (
  createHash("sha256").update(bytes).digest("hex") !==
  pkg.skillFinder.htmlSha256
)
  throw Error("Bundled catalog checksum mismatch. Reinstall Skill Finder.");
const windows = process.platform === "win32";
const python = windows
  ? [["py", "-3"], ["python"], ["python3"]]
  : [["python3"], ["python"]];
if (!args.includes("--offline")) {
  for (const [exe, ...prefix] of python) {
    const options = [...prefix, "-B", "-E", "-s", "-S"];
    const probe = spawnSync(
      exe,
      [
        ...options,
        "-c",
        "import sys,sqlite3,ssl; sys.exit(sys.version_info < (3,12))",
      ],
      { stdio: "ignore", timeout: 5000, windowsHide: true },
    );
    if (probe.status !== 0) continue;
    const child = spawnSync(
      exe,
      [...options, here("app/desktop.py"), ...args],
      { stdio: "inherit" },
    );
    if (child.error) throw child.error;
    process.exit(child.status ?? 1);
  }
  console.log("Python 3.12+ unavailable. Using the offline edition.");
}
if (args.includes("--smoke-test")) {
  console.log("OK: verified offline Skill Finder " + pkg.version);
  process.exit(0);
}
const url = pathToFileURL(html).href;
console.log(url);
if (!args.includes("--no-browser")) {
  const [exe, ...prefix] = windows
    ? ["rundll32.exe", "url.dll,FileProtocolHandler"]
    : process.platform === "darwin"
      ? ["open"]
      : ["xdg-open"];
  const opened = spawnSync(exe, [...prefix, url], {
    stdio: "ignore",
    timeout: 10000,
  });
  if (opened.status !== 0)
    console.warn("Open the file address above in a browser.");
}
