/* global process, console */
// check-federation (task T23, FR-001-07, plan R2 and R3).
//   check-federation remote <remote dist>   React, React DOM, the router and the shared GetAudits
//                                           packages must come from the host, not the remote.
//   check-federation host <host dist>       exactly one production copy of React, React DOM and
//                                           the router.
// Source maps are the main evidence; chunks without one are scanned for marker strings. The
// checks fail closed: a missing import map or no React in the host is an error, not a pass.
// Exit 0 clean (warnings allowed), 1 on any error, 2 when the build is missing.
import { join } from "node:path";
import { BuildShapeError, here, isMain, listFiles, loadJson, mapSources, read } from "../lib/dist.mjs";

const SHARED = ["react", "react-dom", "react-router", "@getaudits/ui-kit", "@getaudits/host-contract"];

const NM = "node_modules/(?:\\.pnpm/[^/]+/node_modules/)?";
/** Source map paths that mean a package was bundled into this chunk. */
const SOURCE_PATTERNS = [
  { name: "react", re: new RegExp(`${NM}react/`), allow: /react\/(jsx-runtime\.js|cjs\/react-jsx-runtime\.production\.js)$/ },
  { name: "react-dom", re: new RegExp(`${NM}react-dom/`) },
  { name: "scheduler (React DOM)", re: new RegExp(`${NM}scheduler/`) },
  { name: "react-router", re: new RegExp(`${NM}react-router/`) },
  { name: "@getaudits/ui-kit", re: /(^|\/)packages\/ui-kit\/|@getaudits\/ui-kit\// },
  { name: "@getaudits/host-contract", re: /(^|\/)packages\/host-contract\/|@getaudits\/host-contract\// },
];
/** Strings found only in a package's own code (checked in builds by hand, T23). */
const MARKERS = [
  { name: "react", text: "react.dev/errors/" },
  { name: "react-router", text: "You should call navigate() in a React.useEffect" },
  { name: "@getaudits/host-contract", text: "useHost must be used inside" },
  { name: "@getaudits/ui-kit", text: "useToast must be used inside ToastProvider" },
];
const FEDERATION_RUNTIME = new RegExp(`${NM}@module-federation/(runtime|runtime-core|sdk)/`);

function jsFiles(dist) {
  return listFiles(dist).filter((n) => /\.m?js$/.test(n));
}

export function checkRemote(dist, allowlist) {
  const errors = [];
  const warnings = [];
  const files = listFiles(dist);
  if (!files.includes("mf-manifest.json")) throw new BuildShapeError(`${dist} has no mf-manifest.json.`);
  const manifest = JSON.parse(read(dist, "mf-manifest.json"));
  const remote = manifest.name ?? "remote";

  for (const name of SHARED) {
    const shared = (manifest.shared ?? []).find((s) => s.name === name);
    if (!shared) {
      errors.push(`mf-manifest.json: ${name} is not listed as shared.`);
      continue;
    }
    const assets = [...(shared.assets?.js?.sync ?? []), ...(shared.assets?.js?.async ?? [])];
    if (assets.length > 0) errors.push(`mf-manifest.json: the remote ships its own ${name} (${assets.join(", ")}).`);
  }

  // The plugin's import map (1.26.1): one helper per shared package with import:!1 and a getter
  // that throws "must be provided by host". Named in plan R3; fail closed if it is missing.
  const importMap = files.find((n) => /(^|\/)_virtual_mf-localSharedImportMap[^/]*\.js$/.test(n));
  if (!importMap) {
    errors.push("no _virtual_mf-localSharedImportMap file: cannot confirm shared packages come from the host.");
  } else {
    const text = read(dist, importMap);
    if (!text.includes("import:!1") || !text.includes("must be provided by host")) {
      errors.push(`${importMap}: shared packages are not marked import: false (has the plugin changed?).`);
    }
    for (const name of SHARED) {
      if (!text.includes(`r(\`${name}\``)) errors.push(`${importMap}: ${name} is not declared as host-provided.`);
    }
  }

  let runtimeCopy = false;
  for (const name of jsFiles(dist)) {
    const sources = mapSources(dist, name);
    if (sources) {
      for (const pattern of SOURCE_PATTERNS) {
        const hit = sources.find((s) => pattern.re.test(s) && !(pattern.allow && pattern.allow.test(s)));
        if (hit) errors.push(`${name} bundles ${pattern.name} (${hit}).`);
      }
      if (sources.some((s) => FEDERATION_RUNTIME.test(s))) runtimeCopy = true;
    }
    const text = read(dist, name);
    for (const marker of MARKERS) {
      if (text.includes(marker.text)) errors.push(`${name} contains ${marker.name} marker "${marker.text}".`);
    }
  }

  if (runtimeCopy) {
    const reason = allowlist?.remotes?.[remote]?.federationRuntimeCopy;
    if (reason) warnings.push(`${remote} bundles its own federation runtime (allowlisted: ${reason}).`);
    else errors.push(`${remote} bundles its own federation runtime and has no allowlist entry (plan R2).`);
  }
  return { errors, warnings };
}

const HOST_PACKAGES = [
  { name: "react", re: new RegExp(`${NM}react/cjs/react\\.(production|development)\\.js$`) },
  { name: "react-dom client", re: new RegExp(`${NM}react-dom/cjs/react-dom-client\\.(production|development)\\.js$`) },
  { name: "react-router", re: new RegExp(`${NM}react-router/dist/(production|development)/index\\.m?js$`) },
];

export function checkHost(dist) {
  const errors = [];
  const found = new Map(HOST_PACKAGES.map((p) => [p.name, []]));
  let maps = 0;
  for (const name of jsFiles(dist)) {
    const sources = mapSources(dist, name);
    if (!sources) continue;
    maps += 1;
    for (const p of HOST_PACKAGES) {
      if (sources.some((s) => p.re.test(s))) found.get(p.name).push(name);
    }
    const dev = sources.find((s) => /\.development\.js$|react-router\/dist\/development\//.test(s));
    if (dev) errors.push(`${name} contains a development build (${dev}); production builds only.`);
  }
  if (maps === 0) throw new BuildShapeError(`${dist} has no source maps; the host check reads them (build.sourcemap).`);
  for (const [name, chunks] of found) {
    if (chunks.length !== 1) errors.push(`${name} is in ${chunks.length} chunks (${chunks.join(", ") || "none"}); expected exactly 1.`);
  }
  return { errors, warnings: [] };
}

export function main(argv, { allowlist, log }) {
  const [mode, dist] = argv;
  try {
    let result;
    if (mode === "remote" && dist) result = checkRemote(dist, allowlist);
    else if (mode === "host" && dist) result = checkHost(dist);
    else {
      log("Usage: check-federation remote <dist> | host <dist>");
      return 2;
    }
    for (const w of result.warnings) log(`warning: ${w}`);
    for (const e of result.errors) log(`error: ${e}`);
    log(`check-federation ${mode}: ${result.errors.length === 0 ? "ok" : `${result.errors.length} error(s)`}`);
    return result.errors.length === 0 ? 0 : 1;
  } catch (err) {
    if (err instanceof BuildShapeError) {
      log(`check-federation: ${err.message}`);
      return 2;
    }
    throw err;
  }
}

if (isMain(import.meta.url)) {
  const allowlist = loadJson(join(here(import.meta.url), "../federation-allowlist.json"));
  process.exitCode = main(process.argv.slice(2), { allowlist, log: (line) => console.log(line) });
}
