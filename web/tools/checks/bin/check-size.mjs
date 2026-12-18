/* global process, console */
// Stub of check-size (T16): reports the gzip size of a build against web/budgets.json and never
// fails. T23 replaces it with the real check (per bundle and first load, failing on overrun).
// Usage: node check-size.mjs <budget key: host | remote> <dist dir>
import { readFileSync, readdirSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { gzipSync } from "node:zlib";

const [key = "host", dist = "dist"] = process.argv.slice(2);
const here = dirname(fileURLToPath(import.meta.url));
const budgets = JSON.parse(readFileSync(join(here, "../../../budgets.json"), "utf8"));

function files(dir) {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    return statSync(path).isDirectory() ? files(path) : [path];
  });
}

const gz = (path) => gzipSync(readFileSync(path)).length;
const assets = files(dist).filter((p) => /\.(js|css)$/.test(p));

// Initial load: files the HTML entry references directly (static imports are not followed yet).
let initial = [];
try {
  const html = readFileSync(join(dist, "index.html"), "utf8");
  const refs = [...html.matchAll(/(?:src|href)="\/?([^"]+\.(?:js|css))"/g)].map((m) => m[1]);
  initial = assets.filter((p) => refs.some((r) => p.replaceAll("\\", "/").endsWith(r)));
} catch {
  initial = assets;
}

const kb = (bytes) => (bytes / 1024).toFixed(1);
const total = assets.reduce((sum, p) => sum + gz(p), 0);
const first = initial.reduce((sum, p) => sum + gz(p), 0);
const budget = budgets[key];
console.log(
  `check-size (stub, reports only): ${key} initial ${kb(first)} KB gzip of budget ${budget} KB; ` +
    `all JS and CSS ${kb(total)} KB in ${assets.length} files` +
    (first / 1024 > budget ? ". OVER BUDGET (T23 will fail this)" : ""),
);
