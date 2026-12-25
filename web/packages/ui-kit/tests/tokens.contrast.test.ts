import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { join, resolve } from "node:path";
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
  ["--ga-color-success-text", "--ga-color-success-bg"],
  ["--ga-color-wait-text", "--ga-color-wait-bg"],
  ["--ga-color-danger-text", "--ga-color-danger-bg"],
  ["--ga-color-accent-text", "--ga-color-selected-bg"],
  // 017 T2: the menu is navy in both themes, with its own text colours.
  ["--ga-color-sidebar-text", "--ga-color-sidebar-bg"],
  ["--ga-color-sidebar-text", "--ga-color-sidebar-hover"],
  ["--ga-color-sidebar-muted", "--ga-color-sidebar-bg"],
  ["--ga-color-sidebar-active-text", "--ga-color-sidebar-active-bg"],
  // Selected rows, active filters and the palette highlight (017 fix): text, muted labels, links.
  ["--ga-color-selected-text", "--ga-color-selected-bg"],
  ["--ga-color-text", "--ga-color-selected-bg"],
  ["--ga-color-text-muted", "--ga-color-selected-bg"],
  ["--ga-color-text", "--ga-color-row-hover"],
  ["--ga-color-link", "--ga-color-row-hover"],
  // 014: brass text, and text on raised cards and the active menu item.
  ["--ga-color-accent-text", "--ga-color-bg"],
  ["--ga-color-accent-text", "--ga-color-surface"],
  ["--ga-color-text", "--ga-color-surface-raised"],
  ["--ga-color-text-muted", "--ga-color-surface-raised"],
  ["--ga-color-link", "--ga-color-surface"],
];
// 023: the page column on the ground, the chosen area, and the marks of the audit strip.
TEXT_PAIRS.push(
  ["--ga-color-text", "--ga-color-ground"],
  ["--ga-color-text-muted", "--ga-color-ground"],
  ["--ga-color-rail-active-text", "--ga-color-rail-active-bg"],
  ["--ga-color-on-primary", "--ga-color-primary-hover"],
);
// Non-text parts (focus ring, borders of inputs, the brass marks) need 3:1 (WCAG 1.4.11).
const UI_PAIRS: Array<[string, string]> = [
  ["--ga-color-focus", "--ga-color-bg"],
  ["--ga-color-focus", "--ga-color-surface"],
  ["--ga-color-border-strong", "--ga-color-bg"],
  ["--ga-color-border-strong", "--ga-color-surface"],
  ["--ga-color-accent", "--ga-color-bg"],
  ["--ga-color-accent", "--ga-color-surface"],
  ["--ga-color-mark", "--ga-color-bg"],
  ["--ga-color-mark-fail", "--ga-color-bg"],
  ["--ga-color-mark-na", "--ga-color-bg"],
  ["--ga-color-mark-na", "--ga-color-surface"],
  ["--ga-color-mark-na", "--ga-color-surface-raised"],
  ["--ga-color-sidebar-accent", "--ga-color-sidebar-active-bg"],
  ["--ga-color-sidebar-accent", "--ga-color-sidebar-bg"],
  ["--ga-color-sidebar-mark", "--ga-color-sidebar-bg"],
  ["--ga-color-sidebar-mark-fail", "--ga-color-sidebar-bg"],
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

// 014: every token the code reads is defined, and motion stays calm (FR-014-01, FR-014-12).
describe("design language tokens", () => {
  const defined = new Set([...css.matchAll(/(--ga-[\w-]+)\s*:/g)].map((m) => m[1]));
  // Read from disk: Vitest blanks `?raw` CSS other than tokens.css and kit.css.
  // Tests run from the ui-kit package folder (pnpm --filter, or CI from it).
  const web = resolve(process.cwd(), "../..");
  const roots = [
    join(web, "packages/ui-kit/src"),
    join(web, "host/src"),
    ...readdirSync(join(web, "remotes")).map((r) => join(web, "remotes", r, "src")),
  ];
  function walk(dir: string, out: string[]): string[] {
    if (!existsSync(dir)) return out;
    for (const name of readdirSync(dir)) {
      const path = join(dir, name);
      if (statSync(path).isDirectory()) walk(path, out);
      else if (/\.(tsx?|css)$/.test(name)) out.push(path);
    }
    return out;
  }

  it("defines every --ga- token used in the kit, the host and the remotes", { timeout: 30_000 }, () => {
    const used = new Set<string>();
    for (const file of roots.flatMap((r) => walk(r, []))) {
      for (const m of readFileSync(file, "utf8").matchAll(/var\((--ga-[\w-]+)/g)) used.add(m[1]!);
    }
    const missing = [...used].filter((name) => !defined.has(name)).sort();
    expect(missing).toEqual([]);
  });

  it("keeps every motion duration at or under 250 ms", () => {
    for (const m of css.matchAll(/--ga-motion-[\w-]+\s*:\s*(\d+)ms/g)) {
      expect(Number(m[1])).toBeLessThanOrEqual(250);
    }
  });

  it("uses no easing that overshoots (no bounce)", () => {
    for (const m of css.matchAll(/cubic-bezier\(([^)]+)\)/g)) {
      const [, y1, , y2] = m[1]!.split(",").map(Number);
      expect(y1).toBeLessThanOrEqual(1);
      expect(y2).toBeLessThanOrEqual(1);
    }
  });

  it("names one family for reading and for titles, titles set wide (023)", () => {
    expect(css).toMatch(/--ga-font-family:\s*"Archivo Variable"/);
    expect(css).toMatch(/--ga-font-family-display:\s*"Archivo Variable"/);
  });
});
