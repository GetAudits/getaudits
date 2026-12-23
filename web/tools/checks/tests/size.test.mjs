/* global URL */
// AC-001-06: check-size measures each bundle against web/budgets.json and fails on an overrun.
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { gzipSync } from "node:zlib";
import { afterEach, describe, expect, it } from "vitest";
import { main, measureHost, measureRemote } from "../bin/check-size.mjs";
import { cleanHost, cleanRemote, cleanup, makeDist, noise } from "./fixtures.mjs";

afterEach(cleanup);

const gz = (dist, name) => gzipSync(readFileSync(join(dist, name))).length;
const WEB = fileURLToPath(new URL("../../../", import.meta.url));

function capture() {
  const lines = [];
  return { lines, log: (line) => lines.push(line), text: () => lines.join("\n") };
}

describe("measure", () => {
  it("host initial load: index.html references and their static imports, not lazy chunks", () => {
    const dist = makeDist(cleanHost());
    const result = measureHost(dist);
    expect(result.files.map((f) => f.name).sort()).toEqual([
      "assets/entry-a.js",
      "assets/index-a.css",
      "assets/react-a.js",
      "assets/shell-a.js",
    ]);
    const expected = ["assets/entry-a.js", "assets/index-a.css", "assets/react-a.js", "assets/shell-a.js"]
      .map((n) => gz(dist, n))
      .reduce((a, b) => a + b, 0);
    expect(result.bytes).toBe(expected);
  });

  it("remote: first load is remoteEntry, its imports and the exposed module's sync chunks", () => {
    const dist = makeDist(cleanRemote());
    const result = measureRemote(dist);
    expect(result.files.map((f) => f.name).sort()).toEqual([
      "assets/App-a.js",
      "assets/hostInit-a.js",
      "assets/utils-a.js",
      "remoteEntry.js",
    ]);
    // Plan A10 (002): each lazily loaded chunk is measured on its own, without what the first
    // load already brought.
    expect(result.lazy.map((l) => l.name)).toEqual(["assets/lazy-a.js"]);
    expect(result.lazy[0].files.map((f) => f.name)).toEqual(["assets/lazy-a.js"]);
  });
});

describe("check-size main", () => {
  const budgets = { host: 5, remote: 5, firstLoad: 9 };

  it("passes within budget and prints size against budget for each bundle", () => {
    const out = capture();
    const host = makeDist(cleanHost());
    const remote = makeDist(cleanRemote());
    expect(main(["host", host], { budgets, log: out.log })).toBe(0);
    expect(main(["remote", remote], { budgets, log: out.log })).toBe(0);
    expect(main(["first-load", host, remote], { budgets, log: out.log })).toBe(0);
    expect(out.lines.filter((l) => l.startsWith("check-size"))).toEqual([
      expect.stringMatching(/^check-size host: \d+\.\d KB gzip of 5 KB budget, ok \(4 files\)$/),
      expect.stringMatching(/^check-size remote: \d+\.\d KB gzip of 5 KB budget, ok \(4 files\)$/),
      // Without a remoteLazyChunk budget, each lazy chunk gets the remote budget.
      expect.stringMatching(
        /^check-size remote lazy assets\/lazy-a\.js: \d+\.\d KB gzip of 5 KB budget, ok \(1 files\)$/,
      ),
      expect.stringMatching(/^check-size first-load: \d+\.\d KB gzip of 9 KB budget, ok \(8 files\)$/),
    ]);
  });

  it("fails over budget, naming the bundle and listing its largest files", () => {
    const out = capture();
    const dist = makeDist(cleanHost({ "assets/shell-a.js": noise(9000) }));
    expect(main(["host", dist], { budgets, log: out.log })).toBe(1);
    expect(out.text()).toMatch(/check-size host: \d+\.\d KB gzip of 5 KB budget, OVER by \d+\.\d KB/);
    expect(out.text()).toMatch(/\d+\.\d KB {2}assets\/shell-a\.js/);
  });

  it("fails when one lazy chunk is over its own budget, naming it", () => {
    const out = capture();
    const remote = makeDist(cleanRemote({ "assets/lazy-a.js": noise(20000) }));
    const code = main(["remote", remote], { budgets: { ...budgets, remoteLazyChunk: 1 }, log: out.log });
    expect(code).toBe(1);
    expect(out.text()).toMatch(/check-size remote lazy assets\/lazy-a\.js: .* OVER by/);
    expect(out.text()).toMatch(/check-size remote: .* ok/);
  });

  it("first load fails when host and remote together exceed it, even if each fits", () => {
    const out = capture();
    const host = makeDist(cleanHost());
    const remote = makeDist(cleanRemote());
    expect(main(["first-load", host, remote], { budgets: { ...budgets, firstLoad: 1 }, log: out.log })).toBe(1);
    expect(out.text()).toMatch(/first-load: .* OVER/);
  });

  it("fails closed when the build is not there or not shaped as expected", () => {
    const out = capture();
    expect(main(["host", makeDist({ "assets/a.js": "x" })], { budgets, log: out.log })).toBe(2);
    expect(main(["remote", makeDist({ "remoteEntry.js": "x" })], { budgets, log: out.log })).toBe(2);
    expect(main(["sideways", "dist"], { budgets, log: out.log })).toBe(2);
    expect(out.text()).toMatch(/index\.html/);
    expect(out.text()).toMatch(/mf-manifest\.json/);
  });

  // 014 T2: fonts have their own budget, in bytes as served (woff2 is already compressed).
  it("fonts: sums every font file of a build against the fonts budget", () => {
    const out = capture();
    const dist = makeDist({ ...cleanHost(), "assets/sans-a.woff2": "s".repeat(3000), "assets/serif-a.woff2": "r".repeat(2000) });
    expect(main(["fonts", dist], { budgets: { ...budgets, fonts: 5 }, log: out.log })).toBe(0);
    expect(out.text()).toMatch(/check-size fonts: 4\.9 KB of 5 KB budget, ok \(2 files\)/);
    expect(main(["fonts", dist], { budgets: { ...budgets, fonts: 4 }, log: out.log })).toBe(1);
    expect(out.text()).toMatch(/fonts: .* OVER/);
  });

  it("fonts: fails closed without a budget or a folder", () => {
    const out = capture();
    expect(main(["fonts", makeDist(cleanHost())], { budgets: { ...budgets, fonts: undefined }, log: out.log })).toBe(2);
    expect(main(["fonts", "/no/such/dist"], { budgets: { ...budgets, fonts: 1 }, log: out.log })).toBe(2);
  });

  const hostDist = join(WEB, "host/dist");
  const remoteDist = join(WEB, "remotes/configuration/dist");
  const built = existsSync(join(hostDist, "index.html")) && existsSync(join(remoteDist, "mf-manifest.json"));

  it.skipIf(!built)("real host and configuration builds fit their budgets (host, remote, first load)", () => {
    const out = capture();
    const real = JSON.parse(readFileSync(join(WEB, "budgets.json"), "utf8"));
    expect(main(["host", hostDist], { budgets: real, log: out.log })).toBe(0);
    expect(main(["remote", remoteDist], { budgets: real, log: out.log })).toBe(0);
    expect(main(["first-load", hostDist, remoteDist], { budgets: real, log: out.log })).toBe(0);
    // Gzips every real asset: under 1 s alone, but over 5 s while `pnpm -r test` runs all packages.
  }, 30000);
});
