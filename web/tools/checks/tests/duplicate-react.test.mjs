/* global URL */
// FR-001-07, plan R2 and R3: remotes take React, the router and the shared packages from the
// host; the host carries exactly one production copy of each.
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { afterEach, describe, expect, it } from "vitest";
import { main } from "../bin/check-federation.mjs";
import { cleanHost, cleanRemote, cleanup, makeDist, mfManifest, SHARED, sharedImportMap, sourceMap, SRC } from "./fixtures.mjs";

afterEach(cleanup);

const WEB = fileURLToPath(new URL("../../../", import.meta.url));
const IMPORT_MAP = "assets/_virtual_mf-localSharedImportMap___mfe_internal__configuration__mf_owner__1-a.js";
const ALLOW = { remotes: { configuration: { federationRuntimeCopy: "plan R2, T19" } } };

function check(args, allowlist = ALLOW) {
  const lines = [];
  const code = main(args, { allowlist, log: (l) => lines.push(l) });
  return { code, text: lines.join("\n") };
}

describe("check-federation remote", () => {
  it("passes a clean remote and names the allowlisted runtime copy as a warning", () => {
    const r = check(["remote", makeDist(cleanRemote())]);
    expect(r.code).toBe(0);
    expect(r.text).toMatch(/warning: configuration bundles its own federation runtime \(allowlisted: plan R2, T19\)/);
  });

  it("fails when a source map shows React bundled into the remote", () => {
    const dist = makeDist(cleanRemote({ "assets/utils-a.js.map": sourceMap([SRC.react]) }));
    const r = check(["remote", dist]);
    expect(r.code).toBe(1);
    expect(r.text).toMatch(/assets\/utils-a\.js bundles react \(.*react\.production\.js\)/);
  });

  it.each([
    ["react-dom", SRC.reactDomClient],
    ["react-router", SRC.router],
    ["@getaudits/ui-kit", SRC.uiKit],
    ["@getaudits/host-contract", SRC.hostContract],
  ])("fails when %s is bundled", (name, source) => {
    const dist = makeDist(cleanRemote({ "assets/App-a.js.map": sourceMap([SRC.app, source]) }));
    const r = check(["remote", dist]);
    expect(r.code).toBe(1);
    expect(r.text).toContain(`bundles ${name}`);
  });

  it("finds a bundled package by its marker text in a chunk with no source map", () => {
    const dist = makeDist(cleanRemote({ "assets/hostInit-a.js": 'throw Error("see https://react.dev/errors/418")' }));
    const r = check(["remote", dist]);
    expect(r.code).toBe(1);
    expect(r.text).toMatch(/assets\/hostInit-a\.js contains react marker/);
  });

  it("fails closed when the shared import map is missing", () => {
    const files = cleanRemote();
    delete files[IMPORT_MAP];
    const r = check(["remote", makeDist(files)]);
    expect(r.code).toBe(1);
    expect(r.text).toMatch(/no _virtual_mf-localSharedImportMap file/);
  });

  it("fails when the import map does not mark a shared package as host-provided", () => {
    const dist = makeDist(cleanRemote({ [IMPORT_MAP]: sharedImportMap(SHARED.filter((n) => n !== "react-router")) }));
    const r = check(["remote", dist]);
    expect(r.code).toBe(1);
    expect(r.text).toMatch(/react-router is not declared as host-provided/);
  });

  it("fails when mf-manifest.json lists assets for a shared package", () => {
    const files = cleanRemote();
    files["mf-manifest.json"] = mfManifest({
      exposeSync: ["assets/App-a.js"],
      sharedAssets: { react: { js: { sync: ["assets/react-x.js"], async: [] }, css: { sync: [], async: [] } } },
    });
    const r = check(["remote", makeDist(files)]);
    expect(r.code).toBe(1);
    expect(r.text).toMatch(/mf-manifest\.json: the remote ships its own react/);
  });

  it("fails on a federation runtime copy that is not allowlisted", () => {
    const r = check(["remote", makeDist(cleanRemote())], { remotes: {} });
    expect(r.code).toBe(1);
    expect(r.text).toMatch(/configuration bundles its own federation runtime and has no allowlist entry/);
  });
});

describe("check-federation host", () => {
  it("passes one production copy of each", () => {
    expect(check(["host", makeDist(cleanHost())]).code).toBe(0);
  });

  it("fails on two copies of React", () => {
    const dist = makeDist(cleanHost({ "assets/shell-a.js.map": sourceMap([SRC.uiKit, SRC.react]) }));
    const r = check(["host", dist]);
    expect(r.code).toBe(1);
    expect(r.text).toMatch(/react is in 2 chunks/);
  });

  it("fails on a development build of React or the router", () => {
    const dist = makeDist(cleanHost({ "assets/shell-a.js.map": sourceMap([SRC.reactDev, SRC.routerDev]) }));
    const r = check(["host", dist]);
    expect(r.code).toBe(1);
    expect(r.text).toMatch(/development build/);
  });

  it("fails closed when React is not found at all", () => {
    const dist = makeDist(cleanHost({ "assets/react-a.js.map": sourceMap([SRC.app]) }));
    const r = check(["host", dist]);
    expect(r.code).toBe(1);
    expect(r.text).toMatch(/react is in 0 chunks/);
  });
});

describe("real builds", () => {
  const hostDist = join(WEB, "host/dist");
  const remoteDist = join(WEB, "remotes/configuration/dist");
  const built = existsSync(join(hostDist, "index.html")) && existsSync(join(remoteDist, "mf-manifest.json"));

  it.skipIf(!built)("host and configuration pass with the repository allowlist", () => {
    const allowlist = JSON.parse(readFileSync(join(WEB, "tools/checks/federation-allowlist.json"), "utf8"));
    expect(check(["host", hostDist], allowlist).code).toBe(0);
    const remote = check(["remote", remoteDist], allowlist);
    expect(remote.text).not.toMatch(/^error/m);
    expect(remote.code).toBe(0);
  });
});
