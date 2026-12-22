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

// 014 T3: the kit in the design language (FR-014-01, 10, 12).
describe("kit.css design language (014)", () => {
  /** The declarations of the first rule whose selector list is exactly `selector`. */
  const rule = (selector: string) => {
    const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const m = new RegExp(`(?:^|\\n)${escaped}\\s*\\{([^}]*)\\}`).exec(kit);
    if (!m) throw new Error(`no rule ${selector}`);
    return m[1]!;
  };

  it("sizes buttons and fields from the density token", () => {
    expect(rule(".ga-button")).toMatch(/min-height:\s*var\(--ga-control-height\)/);
    expect(rule(".ga-input,\n.ga-tags")).toMatch(/min-height:\s*var\(--ga-control-height\)/);
  });

  it("sets titles in the display serif", () => {
    for (const s of [".ga-page-header__title", ".ga-dialog__title", ".ga-empty-state__title", ".ga-side-panel__title"]) {
      expect(rule(s), s).toMatch(/font-family:\s*var\(--ga-font-family-display\)/);
    }
  });

  it("draws tables as a ledger: aligned figures, density padding, row lines only, no box", () => {
    expect(rule(".ga-table")).toMatch(/font-variant-numeric:\s*var\(--ga-font-numeric\)/);
    expect(rule(".ga-table th,\n.ga-table td")).toMatch(/padding:\s*var\(--ga-row-padding-y\)/);
    expect(rule(".ga-table th,\n.ga-table td")).toMatch(/border-bottom:\s*1px solid var\(--ga-color-hairline\)/);
    expect(kit).not.toMatch(/\.ga-table[^{]*\{[^}]*border-(left|right)\s*:/);
    expect(rule(".ga-data-table__scroll")).not.toMatch(/border:/);
  });

  it("gives cards and dialogs the large radius and depth, not borders", () => {
    for (const s of [".ga-card", ".ga-dialog"]) {
      expect(rule(s), s).toMatch(/border-radius:\s*var\(--ga-radius-lg\)/);
      expect(rule(s), s).not.toMatch(/border:\s*1px/);
    }
  });

  it("keeps buttons still on hover (quiet motion)", () => {
    const hover = [...kit.matchAll(/([^{}]*\.ga-button[^{}]*:hover[^{}]*)\{([^}]*)\}/g)];
    expect(hover.length).toBeGreaterThan(0);
    for (const [, sel, body] of hover) expect(body, sel).not.toMatch(/transform:/);
  });

  it("caps the page content width", () => {
    expect(rule(".ga-shell__main")).toMatch(/max-width:\s*var\(--ga-content-max-width\)/);
  });
});
