// 014 T2, 023 T1: the font the tokens name is self-hosted, one Latin file with both axes,
// swapped in, and the interface font is preloaded by the page.
import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

// Tests run from the host package folder.
const host = process.cwd();
const fonts = readFileSync(resolve(host, "src/fonts.css"), "utf8");
const tokens = readFileSync(resolve(host, "../packages/ui-kit/src/tokens.css"), "utf8");
const html = readFileSync(resolve(host, "index.html"), "utf8");
const main = readFileSync(resolve(host, "src/main.tsx"), "utf8");

const faces = [...fonts.matchAll(/@font-face\s*\{([^}]*)\}/g)].map((m) => m[1]!);
const family = (face: string) => /font-family:\s*"([^"]+)"/.exec(face)?.[1];
const src = (face: string) => /url\("([^"]+)"\)/.exec(face)?.[1];

describe("fonts", () => {
  it("has a face for the first family of each font token", () => {
    for (const token of ["--ga-font-family", "--ga-font-family-display"]) {
      const first = new RegExp(`${token}:\\s*"([^"]+)"`).exec(tokens)?.[1];
      expect(first, token).toBeTruthy();
      expect(faces.map(family)).toContain(first);
    }
  });

  it("serves one Latin woff2 file with the width axis, which exists, with swap", () => {
    expect(faces).toHaveLength(1);
    for (const face of faces) {
      const url = src(face)!;
      expect(url).toMatch(/-latin-wdth-normal\.woff2$/);
      expect(existsSync(resolve(host, "src", url)), url).toBe(true);
      expect(face).toMatch(/font-display:\s*swap/);
      expect(face).toMatch(/unicode-range:/);
    }
  });

  it("loads the faces before the kit, and preloads the interface font", () => {
    expect(main.indexOf('import "./fonts.css"')).toBeGreaterThanOrEqual(0);
    expect(main.indexOf('import "./fonts.css"')).toBeLessThan(main.indexOf("tokens.css"));
    expect(html).toMatch(/rel="preload"\s+href="[^"]*archivo-latin-wdth-normal\.woff2"\s+as="font"/);
  });
});
