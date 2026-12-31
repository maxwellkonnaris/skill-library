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
const reader = await build({
  stdin: {
    contents: 'export { getDocument, PDFWorker } from "pdfjs-dist";',
    resolveDir: process.cwd(),
  },
  bundle: true,
  format: "iife",
  globalName: "paperReader",
  write: false,
  minify: true,
  target: "es2022",
  define: { "import.meta.url": "undefined" },
});
writeFileSync("build/reader.js", reader.outputFiles[0].text);
await build({
  entryPoints: ["node_modules/pdfjs-dist/build/pdf.worker.mjs"],
  format: "iife",
  target: "es2022",
  minify: true,
  outfile: "build/worker.js",
});
const licenses = [
  "react",
  "react-dom",
  "scheduler",
  "fflate",
  "lucide-react",
  "pdfjs-dist",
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
