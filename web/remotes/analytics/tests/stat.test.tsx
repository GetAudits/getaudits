// 016 T3 (FR-016-05): the Stat figure tile, kept in analytics since 018 (the only module with figures).
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Stat } from "../src/shared/Stat";
import { expectNoAxeViolations } from "./a11y";

describe("Stat (FR-016-05)", () => {
  it("shows a label, the figure and the change line", async () => {
    const { container } = render(<Stat label="Audits completed" value="128" change="+12% on the 30 days before" />);
    const tile = screen.getByRole("group", { name: "Audits completed" });
    expect(within(tile).getByText("128")).toBeTruthy();
    expect(within(tile).getByText("+12% on the 30 days before")).toBeTruthy();
    await expectNoAxeViolations(container);
  });

  it("draws a score ring when given a score", () => {
    render(<Stat label="Average score" value="86%" score={86} />);
    const tile = screen.getByRole("group", { name: "Average score" });
    expect(tile.querySelector(".ga-instrument")).toBeTruthy();
  });

  it("draws no ring and no change line when they are not given", () => {
    render(<Stat label="In progress" value="4" />);
    const tile = screen.getByRole("group", { name: "In progress" });
    expect(tile.querySelector(".ga-instrument")).toBeNull();
    expect(tile.querySelector(".an-stat__change")).toBeNull();
  });
});
