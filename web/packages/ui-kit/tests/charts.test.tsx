import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { BarChart, DateRangeField, LineChart, Sparkline } from "../src";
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

describe("LineChart", () => {
  const labels = ["Jan", "Feb", "Mar"];
  const series = [
    { name: "Score", points: [80, null, 95] },
    { name: "Target", points: [90, 90, 90] },
  ];

  it("draws each series with its own dash pattern and a legend, and hides the table until asked", async () => {
    const { container } = render(
      <LineChart title="Score by month" labels={labels} series={series} />,
    );
    const figure = screen.getByRole("figure", { name: "Score by month" });
    const lines = figure.querySelectorAll(".ga-line-chart__svg path.ga-line");
    expect(lines).toHaveLength(2);
    expect(lines[0]?.getAttribute("stroke-dasharray")).not.toBe(
      lines[1]?.getAttribute("stroke-dasharray"),
    );
    expect(within(figure).getByText("Score")).toBeTruthy();
    // The data table is always in the page for screen readers, shown on request.
    const table = screen.getByRole("table", { name: "Score by month" });
    expect(table.closest(".ga-visually-hidden")).not.toBeNull();
    expect(within(table).getAllByRole("row").map((r) => r.textContent)).toEqual([
      "PeriodScoreTarget",
      "Jan8090",
      "FebNo data90",
      "Mar9590",
    ]);
    await userEvent.click(screen.getByRole("button", { name: "Show table" }));
    expect(screen.getByRole("table").closest(".ga-visually-hidden")).toBeNull();
    expect(screen.getByRole("button", { name: "Hide table" })).toBeTruthy();
    await expectNoAxeViolations(container);
  });

  it("breaks the line at a missing point", () => {
    render(<LineChart title="Score" labels={labels} series={[{ name: "Score", points: [80, null, 95] }]} />);
    const d = screen.getByRole("figure").querySelector("path.ga-line")?.getAttribute("d") ?? "";
    expect(d.match(/M/g)).toHaveLength(2);
  });
});

describe("Sparkline", () => {
  it("is described in words and its drawing is hidden from screen readers", async () => {
    const { container } = render(<Sparkline label="Score, last 8 weeks" values={[70, 72, null, 90]} />);
    expect(container.querySelector("svg")?.getAttribute("aria-hidden")).toBe("true");
    expect(screen.getByText("Score, last 8 weeks: from 70 to 90, lowest 70, highest 90")).toBeTruthy();
    await expectNoAxeViolations(container);
  });

  it("handles no values", () => {
    render(<Sparkline label="Score" values={[null]} />);
    expect(screen.getByText("Score: no data")).toBeTruthy();
  });
});

describe("DateRangeField", () => {
  it("edits both dates and reports the range", async () => {
    const onChange = vi.fn();
    const { container } = render(
      <DateRangeField label="Period" from="2027-01-01" to="2027-01-06" onChange={onChange} />,
    );
    expect(screen.getByRole("group", { name: "Period" })).toBeTruthy();
    const from = screen.getByLabelText("From") as HTMLInputElement;
    expect(from.value).toBe("2027-01-01");
    fireEvent.change(from, { target: { value: "2026-12-20" } });
    expect(onChange).toHaveBeenLastCalledWith({ from: "2026-12-20", to: "2027-01-06" });
    await expectNoAxeViolations(container);
  });

  it("explains a range that ends before it starts or is too long", () => {
    const { rerender } = render(
      <DateRangeField label="Period" from="2027-01-06" to="2027-01-01" onChange={() => {}} />,
    );
    expect(screen.getByText("The end date is before the start date.")).toBeTruthy();
    rerender(
      <DateRangeField label="Period" from="2025-01-01" to="2027-01-01" maxDays={366} onChange={() => {}} />,
    );
    expect(screen.getByText("Choose at most 366 days.")).toBeTruthy();
    expect(screen.getByLabelText("To").getAttribute("aria-invalid")).toBe("true");
  });
});
