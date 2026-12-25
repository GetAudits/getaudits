import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { BarChart } from "@getaudits/ui-parts/charts";
import { expectNoAxeViolations } from "./a11y";

// 007 T16 (plan A17; BR-007-07, AC-007-11): every chart shows the same numbers as text.

const bars = [
  { id: "a", label: "North", value: 92.5 },
  { id: "b", label: "South", value: 40 },
  { id: "c", label: "East", value: null },
];

describe("BarChart", () => {
  it("is a table with the same numbers, the bars drawn to scale", async () => {
    const { container } = render(
      <BarChart
        title="Average score by site"
        labelHeader="Site"
        valueLabel="Average %"
        data={bars}
        max={100}
      />,
    );
    const table = screen.getByRole("table", { name: "Average score by site" });
    const rows = within(table).getAllByRole("row");
    expect(rows.map((r) => r.textContent)).toEqual([
      "SiteAverage %",
      "North92.5",
      "South40",
      "EastNo data",
    ]);
    const fills = container.querySelectorAll<HTMLElement>(".ga-bar__fill");
    expect([...fills].map((f) => f.style.width)).toEqual(["92.5%", "40%", "0%"]);
    await expectNoAxeViolations(container);
  });

  it("scales to the largest value when no maximum is given, and formats values", () => {
    const { container } = render(
      <BarChart
        title="Open actions"
        valueLabel="Open"
        labelHeader="Priority"
        data={[
          { label: "High", value: 10 },
          { label: "Low", value: 5 },
        ]}
        format={(v) => `${v} open`}
      />,
    );
    expect(screen.getByRole("columnheader", { name: "Priority" })).toBeTruthy();
    expect(screen.getByText("5 open")).toBeTruthy();
    const fills = container.querySelectorAll<HTMLElement>(".ga-bar__fill");
    expect([...fills].map((f) => f.style.width)).toEqual(["100%", "50%"]);
  });

  it("lets keyboard users pick a bar when selectable", async () => {
    const onSelect = vi.fn();
    const { container } = render(
      <BarChart
        title="Average score by site"
        labelHeader="Site"
        valueLabel="Average %"
        data={bars}
        selectedId="b"
        onSelect={onSelect}
      />,
    );
    const south = screen.getByRole("button", { name: "South, 40" });
    expect(south.getAttribute("aria-pressed")).toBe("true");
    await userEvent.tab();
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "North, 92.5" }));
    await userEvent.keyboard("{Enter}");
    expect(onSelect).toHaveBeenCalledWith(bars[0]);
    await expectNoAxeViolations(container);
  });

  it("does not offer a bar without an id as a choice", () => {
    const onSelect = vi.fn();
    render(
      <BarChart
        title="By category"
        labelHeader="Category"
        valueLabel="Incidents"
        data={[{ id: "c1", label: "Food", value: 3 }, { label: "Not set", value: 2 }]}
        onSelect={onSelect}
      />,
    );
    expect(screen.getByRole("button", { name: "Food, 3" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Not set/ })).toBeNull();
    expect(screen.getByRole("rowheader", { name: "Not set" })).toBeTruthy();
  });

  it("says so when there is nothing to show", () => {
    render(<BarChart title="Empty" labelHeader="Site" valueLabel="Count" data={[]} />);
    expect(screen.getByText("No data for this period.")).toBeTruthy();
  });
});
