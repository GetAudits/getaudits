import { describe, expect, it } from "vitest";
import charts from "../../ui-parts/src/charts.css?raw";
import card from "../../ui-parts/src/card.css?raw";
import chooser from "../../ui-parts/src/chooser.css?raw";
import reorder from "../../ui-parts/src/reorder.css?raw";
import stepper from "../../ui-parts/src/stepper.css?raw";
import main from "../src/kit.css?raw";
import menu from "../src/menu.css?raw";
import phone from "../src/phone.css?raw";
import tokens from "../src/tokens.css?raw";

// The styles of the kit subpaths follow the same rules as the main file (023).
const kit = [phone, main, menu, card, charts, chooser, reorder, stepper].join("\n");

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

  it("switches motion off for people who ask for reduced motion, but keeps the busy button turning", () => {
    expect(reduced).toMatch(/animation-duration:\s*0\.01ms\s*!important/);
    expect(reduced).toMatch(/transition-duration:\s*0\.01ms\s*!important/);
    expect(reduced).toMatch(/:not\(\.ga-button__spinner\)/);
  });

  it("keeps transforms under reduced motion, since they draw chevrons and place the score ring (014 T4)", () => {
    expect(reduced.slice(0, reduced.indexOf("\n}\n"))).not.toMatch(/transform:/);
  });

  it("stops motion on every element under the theme, not only kit classes (014 T4)", () => {
    expect(reduced).toMatch(/\.ga-theme \*:not\(\.ga-button__spinner\),\s*\.ga-theme \*::before,\s*\.ga-theme \*::after\s*\{/);
  });

  it("animates the main surfaces", () => {
    for (const selector of [
      ".ga-shell__main > *",
      ".ga-dialog__overlay",
      ".ga-dialog",
      ".ga-toast",
      ".ga-side-panel",
      ".ga-bar__fill",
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

  it("sets titles in the display face, wide", () => {
    for (const s of [".ga-page-header__title", ".ga-dialog__title", ".ga-empty-state__title", ".ga-side-panel__title"]) {
      expect(rule(s), s).toMatch(/font-family:\s*var\(--ga-font-family-display\)/);
      expect(rule(s), s).toMatch(/font-stretch:\s*var\(--ga-font-stretch-display\)/);
    }
  });

  it("draws tables as a ledger: aligned figures, density padding, row lines only, no box", () => {
    expect(rule(".ga-table")).toMatch(/font-variant-numeric:\s*var\(--ga-font-numeric\)/);
    expect(rule(".ga-table th,\n.ga-table td")).toMatch(/padding:\s*var\(--ga-row-padding-y\)/);
    expect(rule(".ga-table th,\n.ga-table td")).toMatch(/border-bottom:\s*1px solid var\(--ga-color-hairline\)/);
    expect(kit).not.toMatch(/\.ga-table[^{]*\{[^}]*border-(left|right)\s*:/);
    expect(rule(".ga-data-table__scroll")).not.toMatch(/border:/);
  });

  it("gives cards and dialogs the large radius; a card is a hairline, a dialog has depth (023)", () => {
    for (const s of [".ga-card", ".ga-dialog"]) {
      expect(rule(s), s).toMatch(/border-radius:\s*var\(--ga-radius-lg\)/);
    }
    expect(rule(".ga-card")).toMatch(/border:\s*1px solid var\(--ga-color-hairline\)/);
    expect(rule(".ga-card")).not.toMatch(/box-shadow/);
    expect(rule(".ga-dialog")).not.toMatch(/border:\s*1px/);
  });

  it("keeps buttons still on hover (quiet motion)", () => {
    const hover = [...kit.matchAll(/([^{}]*\.ga-button[^{}]*:hover[^{}]*)\{([^}]*)\}/g)];
    expect(hover.length).toBeGreaterThan(0);
    for (const [, sel, body] of hover) expect(body, sel).not.toMatch(/transform:/);
  });

  it("caps the page content width", () => {
    expect(rule(".ga-shell__main")).toMatch(/max-width:\s*var\(--ga-content-max-width\)/);
  });

  it("keeps the button text colour on a link drawn as a button (014 T4, axe contrast)", () => {
    expect(rule(".ga-theme a.ga-button")).toMatch(/color:\s*var\(--ga-color-text\)/);
    expect(rule(".ga-theme a.ga-button")).toMatch(/text-decoration:\s*none/);
    expect(rule(".ga-theme a.ga-button--primary")).toMatch(/color:\s*var\(--ga-color-on-primary\)/);
    expect(rule(".ga-theme a.ga-button--danger")).toMatch(/color:\s*var\(--ga-color-on-danger\)/);
  });

  it("keeps a tall dialog inside the screen: the body scrolls, header and footer stay (014 T4, phone)", () => {
    expect(rule(".ga-dialog")).toMatch(/max-height:\s*calc\(100dvh - 2rem\)/);
    expect(rule(".ga-dialog__body")).toMatch(/min-height:\s*0/);
    expect(rule(".ga-dialog__body")).toMatch(/flex:\s*1 1 auto/);
    expect(rule(".ga-dialog__header,\n.ga-dialog__footer")).toMatch(/flex-shrink:\s*0/);
  });

  it("wraps the header at any width rather than squeezing it, and never breaks a link or button (014 T4, 015 T6)", () => {
    // A tablet with the side menu open has too little room too, not only a phone.
    expect(rule(".ga-header")).toMatch(/flex-wrap:\s*wrap/);
    expect(rule(".ga-header")).toMatch(/min-height:\s*var\(--ga-header-height\)/);
    expect(rule(".ga-header")).not.toMatch(/(^|[^-])height:\s*var/);
    // Its controls stay on one line; the company name shortens instead (029).
    expect(rule(".ga-header__end")).not.toMatch(/flex-wrap:\s*wrap/);
    expect(rule(".ga-header__end")).toMatch(/min-width:\s*0/);
    expect(rule(".ga-header__end :is(a, button)")).toMatch(/white-space:\s*nowrap/);
  });

  it("lets inline code wrap anywhere, so long paths fit a phone (014 T4)", () => {
    expect(rule(".ga-theme code")).toMatch(/overflow-wrap:\s*anywhere/);
  });

  it("styles a sortable header like the others (caps and spacing inherited, 014 T4)", () => {
    expect(rule(".ga-table__sort")).toMatch(/text-transform:\s*inherit/);
    expect(rule(".ga-table__sort")).toMatch(/letter-spacing:\s*inherit/);
  });
});
