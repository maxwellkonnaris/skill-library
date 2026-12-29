import { build } from "esbuild";
import { execFileSync } from "node:child_process";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
process.chdir(fileURLToPath(new URL(".", import.meta.url)));
mkdirSync("build", { recursive: true });
const result = await build({
  absWorkingDir: process.cwd(),
  entryPoints: ["src/main.tsx"],
  bundle: true,
  write: false,
  minify: true,
  legalComments: "inline",
  target: "es2021",
  define: { "process.env.NODE_ENV": '"production"' },
});
writeFileSync("build/app.js", result.outputFiles[0].text);
const licenses = [
  "react",
  "react-dom",
  "scheduler",
  "fflate",
  "lucide-react",
].map(
  (name) =>
    name + "\n" + readFileSync("node_modules/" + name + "/LICENSE", "utf8"),
);
writeFileSync("build/credits.txt", licenses.join("\n\n"));
execFileSync(
  process.env.PYTHON || (process.platform === "win32" ? "python" : "python3"),
  ["assemble.py", ...process.argv.slice(2)],
  { stdio: "inherit" },
);
