import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const source = path.join(root, "node_modules", "dompurify", "dist", "purify.es.mjs");
const targets = [
  path.join(root, "node_modules", "monaco-editor", "esm", "vs", "base", "browser", "dompurify", "dompurify.js"),
];

function fail(msg) {
  console.error(`[patch-monaco-dompurify] ${msg}`);
  process.exit(1);
}

if (!fs.existsSync(source)) fail(`missing source: ${source}`);
let content = fs.readFileSync(source, "utf8");
content = content.replace(/\n\/\/# sourceMappingURL=.*\n?$/, "\n");

const m = content.match(/@license DOMPurify\s+([0-9]+\.[0-9]+\.[0-9]+)/);
if (!m) fail("could not determine DOMPurify version from source");
const version = m[1];
const parts = version.split(".").map((n) => Number(n));
if (parts.length !== 3 || parts.some((n) => !Number.isFinite(n))) fail(`invalid version: ${version}`);
const [major, minor, patch] = parts;
const ok = major > 3 || (major === 3 && (minor > 5 || (minor === 5 && patch >= 0)));
if (!ok) fail(`source DOMPurify version ${version} is below required 3.5.0`);

let patched = 0;
for (const target of targets) {
  if (!fs.existsSync(target)) fail(`missing target: ${target}`);
  const before = fs.readFileSync(target, "utf8");
  if (before === content) {
    console.log(`[patch-monaco-dompurify] already patched: ${path.relative(root, target)} (${version})`);
    continue;
  }
  fs.writeFileSync(target, content);
  const after = fs.readFileSync(target, "utf8");
  if (!after.includes(`DOMPurify ${version}`)) fail(`verification failed after patch: ${target}`);
  patched += 1;
  console.log(`[patch-monaco-dompurify] patched: ${path.relative(root, target)} (${version})`);
}

if (patched === 0) {
  console.log(`[patch-monaco-dompurify] no changes needed (${version})`);
}
