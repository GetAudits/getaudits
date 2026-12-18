// Throwaway build folders shaped like the real host and remote builds (federation plugin 1.26.1).
import { randomBytes } from "node:crypto";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";

const made = [];

/** Text that gzip cannot shrink much, so sizes are predictable enough to cross a budget. */
export function noise(bytes) {
  return `/*${randomBytes(bytes).toString("base64")}*/`;
}

export function makeDist(files) {
  const root = mkdtempSync(join(tmpdir(), "ga-checks-"));
  made.push(root);
  for (const [name, content] of Object.entries(files)) {
    const path = join(root, name);
    mkdirSync(dirname(path), { recursive: true });
    writeFileSync(path, typeof content === "string" ? content : JSON.stringify(content), "utf8");
  }
  return root;
}

export function cleanup() {
  while (made.length) rmSync(made.pop(), { recursive: true, force: true });
}

export function sourceMap(sources) {
  return { version: 3, sources, mappings: "" };
}

const NM = "../../node_modules/.pnpm";
export const SRC = {
  app: "../../src/App.tsx",
  jsxRuntime: `${NM}/react@19.3.1/node_modules/react/cjs/react-jsx-runtime.production.js`,
  react: `${NM}/react@19.3.1/node_modules/react/cjs/react.production.js`,
  reactDev: `${NM}/react@19.3.1/node_modules/react/cjs/react.development.js`,
  reactDomClient: `${NM}/react-dom@19.3.1/node_modules/react-dom/cjs/react-dom-client.production.js`,
  router: `${NM}/react-router@7.18.8/node_modules/react-router/dist/production/index.mjs`,
  routerDev: `${NM}/react-router@7.18.8/node_modules/react-router/dist/development/index.mjs`,
  uiKit: "../../../packages/ui-kit/src/data/DataTable.tsx",
  hostContract: "../../../packages/host-contract/src/react.tsx",
  mfRuntime: `${NM}/@module-federation+runtime@2.9.7/node_modules/@module-federation/runtime/dist/index.js`,
};

export const SHARED = ["react", "react-dom", "react-router", "@getaudits/ui-kit", "@getaudits/host-contract"];

/** The federation plugin's import map for a remote whose shared packages all come from the host. */
export function sharedImportMap(names = SHARED) {
  const entries = names
    .map((n) => `${JSON.stringify(n)}:r(\`${n}\`,\`1.0.0\`,\`default\`,!0,{singleton:!0})`)
    .join(",");
  return (
    "var e=e=>async()=>{throw Error(`[Module Federation] Shared module '${e}' must be provided by host`)}," +
    "r=(t,r,i,a,o)=>({name:t,get:e(t),shareConfig:{...o,import:!1}})," +
    `i={${entries}};export{i as usedShared};`
  );
}

export function mfManifest({ name = "configuration", sharedAssets = {}, exposeSync, exposeAsync = [], css = [] }) {
  const empty = { js: { async: [], sync: [] }, css: { async: [], sync: [] } };
  return {
    id: name,
    name,
    metaData: { name, remoteEntry: { name: "remoteEntry.js", path: "", type: "module" } },
    shared: SHARED.map((n) => ({ name: n, version: "1.0.0", singleton: true, assets: sharedAssets[n] ?? empty })),
    remotes: [],
    exposes: [
      { id: `${name}:App`, name: "App", path: "./App", assets: { js: { sync: exposeSync, async: exposeAsync }, css: { sync: css, async: [] } } },
    ],
  };
}

/** A remote build that passes: app code, the JSX runtime and the allowlisted federation runtime. */
export function cleanRemote(overrides = {}) {
  return {
    "remoteEntry.js": `import"./assets/hostInit-a.js";${noise(200)}`,
    "remoteEntry.js.map": sourceMap([SRC.mfRuntime]),
    "assets/hostInit-a.js": noise(100),
    "assets/App-a.js": `import"./utils-a.js";${noise(300)}`,
    "assets/App-a.js.map": sourceMap([SRC.app, SRC.jsxRuntime]),
    "assets/utils-a.js": noise(100),
    "assets/utils-a.js.map": sourceMap([SRC.mfRuntime]),
    "assets/lazy-a.js": noise(100),
    "assets/_virtual_mf-localSharedImportMap___mfe_internal__configuration__mf_owner__1-a.js": sharedImportMap(),
    "mf-manifest.json": mfManifest({ exposeSync: ["assets/App-a.js", "assets/utils-a.js"], exposeAsync: ["assets/lazy-a.js"] }),
    ...overrides,
  };
}

/** A host build that passes: one production copy of React, React DOM and the router. */
export function cleanHost(overrides = {}) {
  return {
    "index.html":
      '<!doctype html><script type="module" src="/assets/entry-a.js"></script>' +
      '<link rel="modulepreload" href="/assets/react-a.js"><link rel="stylesheet" href="/assets/index-a.css">',
    "assets/entry-a.js": `import"./shell-a.js";const l=()=>import("./lazy-a.js");${noise(300)}`,
    "assets/entry-a.js.map": sourceMap([SRC.app]),
    "assets/shell-a.js": noise(200),
    "assets/shell-a.js.map": sourceMap([SRC.uiKit, SRC.hostContract]),
    "assets/react-a.js": noise(200),
    "assets/react-a.js.map": sourceMap([SRC.react, SRC.reactDomClient, SRC.jsxRuntime, SRC.router]),
    "assets/lazy-a.js": noise(5000),
    "assets/index-a.css": noise(100),
    ...overrides,
  };
}
