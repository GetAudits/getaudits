import { describe, expect, it } from "vitest";
import css from "../src/tokens.css?raw";
import { contrastRatio, parseThemes } from "../src/theme/contrast";

// [text token, background token] pairs that must reach 4.5:1 (WCAG AA, normal text).
const TEXT_PAIRS: Array<[string, string]> = [
  ["--ga-color-text", "--ga-color-bg"],
  ["--ga-color-text", "--ga-color-surface"],
  ["--ga-color-text-muted", "--ga-color-bg"],
  ["--ga-color-text-muted", "--ga-color-surface"],
  ["--ga-color-link", "--ga-color-bg"],
  ["--ga-color-on-primary", "--ga-color-primary"],
  ["--ga-color-on-danger", "--ga-color-danger"],
  ["--ga-color-danger-text", "--ga-color-bg"],
  ["--ga-color-success-text", "--ga-color-bg"],
  ["--ga-color-text", "--ga-color-sidebar-bg"],
  ["--ga-color-sidebar-active-text", "--ga-color-sidebar-active-bg"],
  ["--ga-color-text", "--ga-color-row-hover"],
  ["--ga-color-link", "--ga-color-row-hover"],
];
// Non-text parts (focus ring, borders of inputs) need 3:1 (WCAG 1.4.11).
const UI_PAIRS: Array<[string, string]> = [
  ["--ga-color-focus", "--ga-color-bg"],
  ["--ga-color-border-strong", "--ga-color-bg"],
];

describe("contrast helpers", () => {
  it("computes known ratios", () => {
    expect(contrastRatio("#000000", "#ffffff")).toBeCloseTo(21, 1);
    expect(contrastRatio("#ffffff", "#ffffff")).toBeCloseTo(1, 5);
    expect(contrastRatio("#777777", "#ffffff")).toBeCloseTo(4.48, 2);
  });
});

describe.each(["light", "dark"] as const)("%s theme tokens", (theme) => {
  const tokens = parseThemes(css)[theme];

  it("defines every token used in the pairs", () => {
    for (const [fg, bg] of [...TEXT_PAIRS, ...UI_PAIRS]) {
      expect(tokens?.[fg], fg).toMatch(/^#[0-9a-f]{6}$/i);
      expect(tokens?.[bg], bg).toMatch(/^#[0-9a-f]{6}$/i);
    }
  });

  it.each(TEXT_PAIRS)("%s on %s reaches 4.5:1", (fg, bg) => {
    expect(contrastRatio(tokens![fg]!, tokens![bg]!)).toBeGreaterThanOrEqual(4.5);
  });

  it.each(UI_PAIRS)("%s on %s reaches 3:1", (fg, bg) => {
    expect(contrastRatio(tokens![fg]!, tokens![bg]!)).toBeGreaterThanOrEqual(3);
  });
});
