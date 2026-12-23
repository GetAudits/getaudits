// Product owner rule (22-12-2026): only minified JavaScript and CSS ship; no TypeScript source,
// source maps or map references reach the package, S3 or CloudFront.
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { checkDeployFiles, main } from "../bin/check-deploy-files.mjs";
import { cleanup, makeDist, sourceMap, SRC } from "./fixtures.mjs";

afterEach(cleanup);

/** One long line, as a minifier writes it. */
const minified = (bytes = 6000) => `const a=1;${"x".repeat(bytes)}export{a};`;

/** The same code as a readable, unminified build would write it. */
const readable = (lines = 400) =>
  Array.from({ length: lines }, (_, i) => `  const value${i} = compute(${i});`).join("\n");

function clean() {
  return {
    "index.html": '<script type="module" src="/assets/entry-a.js"></script>',
    "remotes.json": { remotes: [] },
    "mf-manifest.json": { name: "forms" },
    "remoteEntry.js": minified(),
    "assets/entry-a.js": minified(),
    "assets/small-a.js": "export const b=2;\n",
    "assets/index-a.css": `.a{color:red}${".b{margin:0}".repeat(500)}`,
    "fonts/serif-a.woff2": "woff2",
    "favicon.ico": "ico",
    "logo.svg": "<svg/>",
  };
}

describe("checkDeployFiles", () => {
  it("passes a build of minified JavaScript, CSS, HTML, JSON, fonts and images", () => {
    expect(checkDeployFiles(makeDist(clean())).errors).toEqual([]);
  });

  it.each([
    ["src/App.tsx", "TypeScript source"],
    ["assets/auth.ts", "TypeScript source"],
    ["types/index.d.ts", "TypeScript source"],
    ["assets/entry-a.js.map", "source map"],
  ])("fails on %s (%s)", (name, kind) => {
    const dist = makeDist({ ...clean(), [name]: name.endsWith(".map") ? sourceMap([SRC.app]) : "x" });
    const { errors } = checkDeployFiles(dist);
    expect(errors).toHaveLength(1);
    expect(errors[0]).toContain(name);
    expect(errors[0]).toContain(kind);
  });

  it("fails on a file type outside the allow list", () => {
    const { errors } = checkDeployFiles(makeDist({ ...clean(), "notes.md": "# notes" }));
    expect(errors).toEqual([expect.stringContaining("notes.md")]);
  });

  it("fails when shipped JavaScript or CSS points to a source map", () => {
    const dist = makeDist({
      ...clean(),
      "assets/entry-a.js": `${minified()}\n//# sourceMappingURL=entry-a.js.map`,
      "assets/index-a.css": `.a{color:red}\n/*# sourceMappingURL=index-a.css.map */`,
    });
    const { errors } = checkDeployFiles(dist);
    expect(errors).toHaveLength(2);
    expect(errors.every((e) => e.includes("sourceMappingURL"))).toBe(true);
  });

  it("fails when JavaScript embeds a TypeScript source path", () => {
    const dist = makeDist({ ...clean(), "assets/entry-a.js": `${minified()}"../../src/auth/cognito.ts"` });
    expect(checkDeployFiles(dist).errors).toEqual([expect.stringContaining("TypeScript source path")]);
  });

  it("fails on unminified JavaScript but not on a small file", () => {
    const dist = makeDist({ ...clean(), "assets/entry-a.js": readable() });
    const { errors } = checkDeployFiles(dist);
    expect(errors).toEqual([expect.stringContaining("not minified")]);
  });
});

describe("main", () => {
  it("returns 0 on a clean build, 1 on a failing one, 2 on a missing folder or bad usage", () => {
    const lines = [];
    const log = (line) => lines.push(line);
    expect(main([makeDist(clean())], { log })).toBe(0);
    expect(main([makeDist({ ...clean(), "a.js.map": "{}" })], { log })).toBe(1);
    expect(main(["/no/such/folder"], { log })).toBe(2);
    expect(main([], { log })).toBe(2);
    expect(lines.some((l) => l.includes("error: a.js.map"))).toBe(true);
  });

  it("fails closed on an extra argument or a file in place of the folder (CodeAnt, PR #530)", () => {
    const lines = [];
    const log = (line) => lines.push(line);
    const dist = makeDist(clean());
    expect(main([dist, "extra"], { log })).toBe(2);
    expect(main([join(dist, "index.html")], { log })).toBe(2);
    expect(lines.filter((l) => l.startsWith("Usage") || l.includes("not a folder"))).toHaveLength(2);
  });
});
