/* global process, console */
// check-deploy-files (product owner rule, 22-12-2026): a folder about to be published or uploaded
// holds only minified JavaScript and CSS plus the page, data, font and image files the site
// serves. No TypeScript source, no source map and no reference to one may reach the package,
// S3 or CloudFront. cd/web-package.sh and cd/rollback-version.sh strip maps, then run this.
//   check-deploy-files <folder>
// Exit 0 clean, 1 on any finding, 2 when the folder is missing or the usage is wrong.
import { existsSync, statSync } from "node:fs";
import { extname } from "node:path";
import { BuildShapeError, isMain, listFiles, read } from "../lib/dist.mjs";

export const ALLOWED = new Set([
  ".js",
  ".mjs",
  ".css",
  ".html",
  ".json",
  ".woff2",
  ".woff",
  ".svg",
  ".png",
  ".ico",
  ".webp",
  ".jpg",
]);
const TYPESCRIPT = /\.(?:tsx?|mts|cts)$/;
const MAP_REFERENCE = /[#@]\s*sourceMappingURL=/;
// A quoted relative or src/ path ending in .ts or .tsx: what a map or a debug build leaves behind.
const TS_PATH = /["'`](?:\.{1,2}\/|\/)?(?:[\w@.+-]+\/)*src\/[\w@.+/-]+\.tsx?["'`]/;
// Minified output keeps lines long; a readable build averages well under this.
const MIN_AVERAGE_LINE = 100;
const MINIFY_FROM_BYTES = 4096;

export function checkDeployFiles(dist) {
  const errors = [];
  for (const name of listFiles(dist)) {
    if (TYPESCRIPT.test(name)) {
      errors.push(`${name}: TypeScript source must not be deployed`);
      continue;
    }
    if (name.endsWith(".map")) {
      errors.push(`${name}: source map must not be deployed (it holds the TypeScript source)`);
      continue;
    }
    const ext = extname(name).toLowerCase();
    if (!ALLOWED.has(ext)) {
      errors.push(`${name}: file type ${ext || "(none)"} is not in the deploy allow list`);
      continue;
    }
    if (![".js", ".mjs", ".css"].includes(ext)) continue;
    const text = read(dist, name);
    if (MAP_REFERENCE.test(text)) errors.push(`${name}: has a sourceMappingURL reference`);
    if (ext !== ".css" && TS_PATH.test(text)) errors.push(`${name}: embeds a TypeScript source path`);
    const lines = text.split("\n").length;
    if (text.length >= MINIFY_FROM_BYTES && text.length / lines < MIN_AVERAGE_LINE) {
      errors.push(`${name}: not minified (${lines} lines in ${text.length} bytes)`);
    }
  }
  return { errors };
}

export function main(argv, { log }) {
  // Exactly one argument, and it must be a folder: a malformed call fails closed (PR #530).
  if (argv.length !== 1 || !argv[0]) {
    log("Usage: check-deploy-files <folder>");
    return 2;
  }
  const [dist] = argv;
  if (existsSync(dist) && !statSync(dist).isDirectory()) {
    log(`check-deploy-files: ${dist} is not a folder.`);
    return 2;
  }
  try {
    const { errors } = checkDeployFiles(dist);
    for (const e of errors) log(`error: ${e}`);
    log(`check-deploy-files: ${errors.length === 0 ? "ok" : `${errors.length} error(s)`}`);
    return errors.length === 0 ? 0 : 1;
  } catch (err) {
    if (err instanceof BuildShapeError) {
      log(`check-deploy-files: ${err.message}`);
      return 2;
    }
    throw err;
  }
}

if (isMain(import.meta.url)) {
  process.exitCode = main(process.argv.slice(2), { log: (line) => console.log(line) });
}
