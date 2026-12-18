/* global process, console */
// check-size (task T23, AC-001-06): gzip size of each bundle against web/budgets.json (plan A4).
//   check-size host <host dist>                        initial load: index.html and its static imports
//   check-size remote <remote dist>                    remoteEntry.js, its imports and the exposed module
//   check-size first-load <host dist> <remote dist>    both together, the first screen a user waits for
// Exit 0 within budget, 1 over budget, 2 when the build is missing or not shaped as expected.
import { join } from "node:path";
import {
  BuildShapeError,
  gzipSize,
  here,
  importClosure,
  isMain,
  kb,
  listFiles,
  loadJson,
  read,
} from "../lib/dist.mjs";

function measure(dist, names) {
  const files = names.map((name) => ({ name, bytes: gzipSize(dist, name) }));
  return { files, bytes: files.reduce((sum, f) => sum + f.bytes, 0) };
}

/** Host initial load: what index.html loads (script, module preloads, stylesheets) and their imports. */
export function measureHost(dist) {
  const files = listFiles(dist);
  if (!files.includes("index.html")) throw new BuildShapeError(`${dist} has no index.html; is it a host build?`);
  const html = read(dist, "index.html");
  const refs = [...html.matchAll(/(?:src|href)="\/?([^"]+\.(?:m?js|css))"/g)].map((m) => m[1]);
  if (refs.length === 0) throw new BuildShapeError(`${dist}/index.html references no scripts or styles.`);
  return measure(dist, importClosure(dist, refs));
}

/** Remote: remoteEntry.js and its imports, plus the exposed modules' sync and async JS and CSS. */
export function measureRemote(dist) {
  const files = listFiles(dist);
  if (!files.includes("mf-manifest.json")) {
    throw new BuildShapeError(`${dist} has no mf-manifest.json; is it a remote build with manifest: true?`);
  }
  const manifest = JSON.parse(read(dist, "mf-manifest.json"));
  const entry = manifest.metaData?.remoteEntry?.name ?? "remoteEntry.js";
  const exposed = (manifest.exposes ?? []).flatMap((e) => [
    ...(e.assets?.js?.sync ?? []),
    ...(e.assets?.js?.async ?? []),
    ...(e.assets?.css?.sync ?? []),
    ...(e.assets?.css?.async ?? []),
  ]);
  if (exposed.length === 0) throw new BuildShapeError(`${dist}/mf-manifest.json lists no exposed assets.`);
  return measure(dist, importClosure(dist, [entry, ...exposed]));
}

function report(label, result, budgetKb, log) {
  const limit = budgetKb * 1024;
  const over = result.bytes > limit;
  log(
    `check-size ${label}: ${kb(result.bytes)} KB gzip of ${budgetKb} KB budget, ` +
      (over ? `OVER by ${kb(result.bytes - limit)} KB` : "ok") +
      ` (${result.files.length} files)`,
  );
  if (over) {
    for (const f of [...result.files].sort((a, b) => b.bytes - a.bytes).slice(0, 10)) {
      log(`  ${kb(f.bytes)} KB  ${f.name}`);
    }
  }
  return over ? 1 : 0;
}

export function main(argv, { budgets, log }) {
  const [mode, a, b] = argv;
  try {
    if (mode === "host" && a) return report("host", measureHost(a), budgets.host, log);
    if (mode === "remote" && a) return report("remote", measureRemote(a), budgets.remote, log);
    if (mode === "first-load" && a && b) {
      const host = measureHost(a);
      const remote = measureRemote(b);
      return report(
        "first-load",
        { files: [...host.files, ...remote.files], bytes: host.bytes + remote.bytes },
        budgets.firstLoad,
        log,
      );
    }
    log("Usage: check-size host <dist> | remote <dist> | first-load <host dist> <remote dist>");
    return 2;
  } catch (err) {
    if (err instanceof BuildShapeError) {
      log(`check-size: ${err.message}`);
      return 2;
    }
    throw err;
  }
}

if (isMain(import.meta.url)) {
  const budgets = loadJson(join(here(import.meta.url), "../../../budgets.json"));
  process.exitCode = main(process.argv.slice(2), { budgets, log: (line) => console.log(line) });
}
