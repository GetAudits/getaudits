// 023 T3 (FR-023-05): one score display; an audit's strip has one mark per question.
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AuditStrip, Score, scoreFigure, stripText } from "../src";
import { expectNoAxeViolations } from "./a11y";

const marksDrawn = (c: HTMLElement, letter: string) =>
  (c.querySelector(`.ga-strip__${letter}`)?.getAttribute("d")?.match(/M/g) ?? []).length;

describe("AuditStrip", () => {
  it("draws one mark per question and says the same in words", () => {
    const { container } = render(<AuditStrip marks="pppf.pno" />);
    expect(["p", "f", "n", "o"].map((l) => marksDrawn(container, l))).toEqual([4, 1, 1, 1]);
    expect(
      screen.getByRole("img", {
        name: "7 questions: 4 answered with no failure, 1 failed, 1 not applicable, 1 not answered yet",
      }),
    ).toBeTruthy();
    expect(stripText("p")).toBe("1 question: 1 answered with no failure");
  });

  it("leaves a wider gap between sections and marks the question in hand", () => {
    const { container } = render(<AuditStrip marks="pp.p" current={2} />);
    expect(container.querySelector(".ga-strip__p")!.getAttribute("d")).toBe("M0 24v-14h6v14zM8 24v-14h6v14zM21 24v-14h6v14z");
    expect(container.querySelector(".ga-strip__here")!.getAttribute("d")).toBe("M21 26h6v2h-6z");
  });

  it("draws nothing without questions and can be decoration", () => {
    expect(render(<AuditStrip marks="" />).container.firstChild).toBeNull();
    const { container } = render(<AuditStrip marks="p" decorative />);
    expect(container.querySelector("svg")!.getAttribute("aria-hidden")).toBe("true");
  });
});

describe("Score", () => {
  it("keeps whole numbers whole and others to one decimal", () => {
    expect([100, 0, 12.345].map(scoreFigure)).toEqual(["100%", "0%", "12.3%"]);
  });

  it("shows one audit as its strip and an average as a bar clamped to 0 to 100", () => {
    const one = render(<Score value={66.66} detail="2 of 3" marks="ppf" />).container;
    // The strip's own words are its hover text (FR-023-08).
    expect(one.querySelector("title")!.textContent).toMatch(/^3 questions: /);
    expect(one.textContent).toMatch(/^66\.7%2 of 3/);
    expect(one.querySelector(".ga-strip")).toBeTruthy();
    expect(one.querySelector(".ga-score__bar")).toBeNull();
    const many = render(<Score value={130} />).container;
    expect(many.querySelector<HTMLElement>(".ga-score__fill")!.style.inlineSize).toBe("100%");
  });

  it("says when there is no score, and still shows the audit's strip", () => {
    const { container } = render(<Score value={null} emptyText="No score" size="sm" marks="po" />);
    expect(container.textContent).toMatch(/^No score/);
    expect(container.firstElementChild!.className).toContain("ga-score--empty");
    expect(container.querySelector(".ga-strip")).toBeTruthy();
    expect(render(<Score value={null} />).container.querySelector(".ga-score__bar")).toBeNull();
  });

  it("has no axe violations", async () => {
    const { container } = render(
      <dl>
        <dt>Score</dt>
        <dd>
          <Score value={86} detail="43 of 50" size="lg" marks="ppf.p" />
        </dd>
      </dl>,
    );
    await expectNoAxeViolations(container);
  });
});
