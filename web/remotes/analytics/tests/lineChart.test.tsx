import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { DateRangeField } from "../src/filters/DateRangeField";
import { LineChart, ticks } from "../src/shared/LineChart";
import { expectNoAxeViolations } from "./a11y";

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

  it("gives 11 lines 11 different looks", () => {
    const many = Array.from({ length: 11 }, (_, i) => ({ name: `Line ${i}`, points: [i, i + 1, i] }));
    const { container } = render(<LineChart title="Many" labels={labels} series={many} />);
    const looks = [...container.querySelectorAll(".ga-line-chart__svg path.ga-line")].map((l) => `${l.getAttribute("class")} ${l.getAttribute("stroke-dasharray")}`);
    expect(new Set(looks).size).toBe(11);
  });

  it("breaks the line at a missing point", () => {
    render(<LineChart title="Score" labels={labels} series={[{ name: "Score", points: [80, null, 95] }]} />);
    const d = screen.getByRole("figure").querySelector("path.ga-line")?.getAttribute("d") ?? "";
    expect(d.match(/M/g)).toHaveLength(2);
  });
});

describe("ticks", () => {
  it("starts counts at zero and keeps whole steps", () => {
    expect(ticks([1, 3], false)).toEqual([0, 1, 2, 3]);
    expect(ticks([0, 40], false)).toEqual([0, 10, 20, 30, 40]);
  });

  it("fits scores to their range and never passes the top", () => {
    expect(ticks([87.2, 91.6], true, 100)).toEqual([86, 88, 90, 92]);
    expect(ticks([100, 100], true, 100).at(-1)).toBe(100);
    expect(ticks([0, 0], true, 100)[0]).toBe(0);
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

describe("LineChart empty line (FR-016-07)", () => {
  it("LineChart shows its title and the empty line when no point has a value", () => {
    const { container } = render(
      <LineChart title="Completed audits" labels={["Mon", "Tue"]} series={[{ name: "Audits", points: [null, null] }]} emptyText="No completed audits in this period." />,
    );
    expect(screen.getByText("Completed audits")).toBeTruthy();
    expect(screen.getByText("No completed audits in this period.")).toBeTruthy();
    expect(container.querySelector("svg.ga-line-chart__svg")).toBeNull();
  });

  it("LineChart still draws when any point has a value", () => {
    const { container } = render(
      <LineChart title="Completed audits" labels={["Mon", "Tue"]} series={[{ name: "Audits", points: [null, 3] }]} emptyText="Nothing" />,
    );
    expect(container.querySelector("svg.ga-line-chart__svg")).toBeTruthy();
    expect(screen.queryByText("Nothing")).toBeNull();
  });
});
