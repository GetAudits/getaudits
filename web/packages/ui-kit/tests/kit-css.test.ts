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
