import { describe, expect, it } from "vitest";
import kit from "../src/kit.css?raw";
import tokens from "../src/tokens.css?raw";

describe("kit.css", () => {
  it("uses tokens, never raw colours", () => {
    expect(kit.length).toBeGreaterThan(0);
    expect(kit).not.toMatch(/#[0-9a-f]{3,8}\b|rgba?\(|hsla?\(/i);
  });

  it("only refers to tokens that tokens.css defines", () => {
    const defined = new Set([...tokens.matchAll(/(--ga-[\w-]+)\s*:/g)].map((m) => m[1]));
    const used = [...kit.matchAll(/var\((--ga-[\w-]+)\)/g)].map((m) => m[1]);
    expect(used.length).toBeGreaterThan(0);
    for (const name of used) expect(defined.has(name), name).toBe(true);
  });
});

describe("kit.css motion (#374)", () => {
  const reduced = kit.slice(kit.lastIndexOf("@media (prefers-reduced-motion: reduce)"));

  it("defines every keyframe animation it uses", () => {
    const defined = new Set([...kit.matchAll(/@keyframes\s+([\w-]+)/g)].map((m) => m[1]));
    const used = [...kit.matchAll(/animation(?:-name)?:\s*([\w-]+)/g)].map((m) => m[1]);
    expect(used.length).toBeGreaterThan(3);
    for (const name of used) expect(defined.has(name), name).toBe(true);
  });

  it("times motion with tokens, not raw durations", () => {
    const motion = kit.slice(0, kit.lastIndexOf("@media (prefers-reduced-motion: reduce)"));
    const declarations = [...motion.matchAll(/(?:transition|animation):[^;]+;/g)].map((m) => m[0]);
    for (const d of declarations) {
      if (d.includes("ga-spin")) continue;
      expect(d, d).not.toMatch(/\b\d+(?:\.\d+)?m?s\b/);
    }
  });

  it("switches motion off for people who ask for reduced motion, but keeps spinners turning", () => {
    expect(reduced).toMatch(/animation-duration:\s*0\.01ms\s*!important/);
    expect(reduced).toMatch(/transition-duration:\s*0\.01ms\s*!important/);
    expect(reduced).toMatch(/:not\(\.ga-spinner__circle\)/);
    expect(reduced).toMatch(/:not\(\.ga-button__spinner\)/);
  });

  it("animates the main surfaces", () => {
    for (const selector of [
      ".ga-shell__main > *",
      ".ga-dialog__overlay",
      ".ga-dialog",
      ".ga-toast",
      ".ga-side-panel",
      ".ga-bar__fill",
      ".ga-card:hover",
      ".ga-button:active",
      ".ga-table tbody tr:hover",
      ".ga-brand__shield",
    ]) {
      expect(kit, selector).toContain(selector);
    }
  });
});
