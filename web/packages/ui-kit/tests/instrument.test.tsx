// 014 T11 (FR-014-08): one score display, a ring and the figure in the display serif.
import { render } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { Instrument, scoreFigure } from "../src";
import { expectNoAxeViolations } from "./a11y";

const valueArc = (c: HTMLElement) => c.querySelector<SVGCircleElement>(".ga-instrument__value");

describe("Instrument", () => {
  it("shows the figure as text and fills the ring to the score", () => {
    const { container } = render(<Instrument value={66.66} detail="2 of 3" />);
    expect(container.textContent).toBe("66.7%2 of 3");
    const [filled, whole] = valueArc(container)!.getAttribute("stroke-dasharray")!.split(" ").map(Number);
    expect(filled! / whole!).toBeCloseTo(0.6666, 3);
    expect(container.querySelector("svg")!.getAttribute("aria-hidden")).toBe("true");
  });

  it("keeps whole numbers whole and clamps the ring to 0 to 100", () => {
    expect(scoreFigure(100)).toBe("100%");
    expect(scoreFigure(0)).toBe("0%");
    expect(scoreFigure(12.345)).toBe("12.3%");
    const { container } = render(<Instrument value={130} />);
    const [filled, whole] = valueArc(container)!.getAttribute("stroke-dasharray")!.split(" ").map(Number);
    expect(filled).toBeCloseTo(whole!, 5);
    const zero = render(<Instrument value={0} />);
    expect(valueArc(zero.container)).toBeNull();
    expect(zero.container.textContent).toBe("0%");
  });

  it("says when there is no score, in the caller's words", () => {
    const { container } = render(<Instrument value={null} emptyText="No score" size="sm" />);
    expect(container.textContent).toBe("No score");
    expect(container.firstElementChild!.className).toContain("ga-instrument--empty");
    expect(valueArc(container)).toBeNull();
  });

  it("comes in three sizes", () => {
    for (const size of ["sm", "md", "lg"] as const) {
      const { container } = render(<Instrument value={50} size={size} />);
      expect(container.firstElementChild!.className).toContain(`ga-instrument--${size}`);
    }
  });

  it("sets the figure in the display serif with tabular figures, the ring in the accent", () => {
    const css = readFileSync("src/kit.css", "utf8");
    const rule = (sel: string) => css.slice(css.indexOf(`${sel} {`), css.indexOf("}", css.indexOf(`${sel} {`)));
    expect(rule(".ga-instrument__figure")).toContain("var(--ga-font-family-display)");
    expect(rule(".ga-instrument")).toContain("var(--ga-font-numeric)");
    expect(rule(".ga-instrument__value")).toContain("var(--ga-color-accent)");
  });

  it("has no axe violations", async () => {
    const { container } = render(
      <dl>
        <dt>Score</dt>
        <dd>
          <Instrument value={86} detail="43 of 50" size="lg" />
        </dd>
      </dl>,
    );
    await expectNoAxeViolations(container);
  });
});
