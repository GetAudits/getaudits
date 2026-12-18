/* global process */
// Helpers for reading a Vite build folder: file lists, gzip sizes, static import closure and
// source maps. Paths returned are relative to the build folder, with forward slashes.
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { dirname, join, posix, relative, sep } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { gzipSync } from "node:zlib";

/** A problem with the build itself (missing or misshaped files): the checks fail closed on it. */
export class BuildShapeError extends Error {}

export const toPosix = (path) => path.split(sep).join("/");

export function listFiles(dist) {
  if (!existsSync(dist)) throw new BuildShapeError(`${dist} does not exist; build first.`);
  const out = [];
  (function walk(dir) {
    for (const name of readdirSync(dir)) {
      const path = join(dir, name);
      if (statSync(path).isDirectory()) walk(path);
      else out.push(toPosix(relative(dist, path)));
    }
  })(dist);
  return out.sort();
}

export const read = (dist, name) => readFileSync(join(dist, name), "utf8");
export const gzipSize = (dist, name) => gzipSync(readFileSync(join(dist, name))).length;

// Static imports in minified output: import"./a.js", from"./a.js", export*from"./a.js".
// Dynamic import("./a.js") is lazy and deliberately not matched (the quote must follow directly).
const STATIC_IMPORT = /\b(?:import|from)\s*["'`](\.{1,2}\/[^"'`]+?\.(?:m?js|css))["'`]/g;

export function staticImports(text) {
  return [...text.matchAll(STATIC_IMPORT)].map((m) => m[1]);
}

/** The entries plus every file they import statically, transitively. */
export function importClosure(dist, entries) {
  const seen = new Set();
  const queue = [...entries];
  while (queue.length) {
    const name = queue.shift();
    if (seen.has(name)) continue;
    if (!existsSync(join(dist, name))) throw new BuildShapeError(`${name} is referenced but not in ${dist}.`);
    seen.add(name);
    if (!/\.m?js$/.test(name)) continue;
    for (const spec of staticImports(read(dist, name))) {
      queue.push(posix.normalize(posix.join(posix.dirname(name), spec)));
    }
  }
  return [...seen];
}

/** Source file paths of a chunk's source map (forward slashes), or null when it has none. */
export function mapSources(dist, name) {
  const map = `${name}.map`;
  if (!existsSync(join(dist, map))) return null;
  const parsed = JSON.parse(read(dist, map));
  return (parsed.sources ?? []).map((s) => s.replaceAll("\\", "/"));
}

export const kb = (bytes) => (bytes / 1024).toFixed(1);

export function loadJson(path) {
  return JSON.parse(readFileSync(path, "utf8"));
}

export const here = (url) => dirname(fileURLToPath(url));

/** True when the module at `url` is the script node was started with. */
export function isMain(url) {
  return Boolean(process.argv[1]) && url === pathToFileURL(process.argv[1]).href;
}
