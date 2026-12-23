// 018 T3: the analytics date range button, presets first, then custom dates.
import { type DateRange } from "../src/filters/DateRangeField";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { DateRangeFilter, presetRange } from "../src/filters/DateRangeFilter";
import { expectNoAxeViolations } from "./a11y";

describe("presetRange", () => {
  it("counts both ends and starts a quarter on its first day", () => {
    expect(presetRange("today", "2026-12-23")).toEqual({ from: "2026-12-23", to: "2026-12-23" });
    expect(presetRange("7d", "2026-12-23")).toEqual({ from: "2026-12-17", to: "2026-12-23" });
    expect(presetRange("30d", "2026-03-01")).toEqual({ from: "2026-01-31", to: "2026-03-01" });
    expect(presetRange("quarter", "2026-12-23")).toEqual({ from: "2026-10-01", to: "2026-12-23" });
    expect(presetRange("quarter", "2026-02-10")).toEqual({ from: "2026-01-01", to: "2026-02-10" });
  });
});

function Range({ initial }: { initial: DateRange }) {
  const [range, setRange] = useState(initial);
  return (
    <>
      <DateRangeFilter label="Audit date" from={range.from} to={range.to} today="2026-12-23" onChange={setRange} />
      <output data-testid="range">{`${range.from}..${range.to}`}</output>
    </>
  );
}

describe("DateRangeFilter", () => {
  it("names the preset on its button and sets the range from a preset", async () => {
    render(
      <main>
        <Range initial={presetRange("30d", "2026-12-23")} />
      </main>,
    );
    const button = screen.getByRole("button", { name: /Audit date: Last 30 days/ });
    fireEvent.click(button);
    const pop = document.getElementById(button.getAttribute("aria-controls")!)!;
    fireEvent.click(within(pop).getByRole("button", { name: "Last 7 days" }));
    expect(screen.getByTestId("range").textContent).toBe("2026-12-17..2026-12-23");
    expect(within(pop).getByRole("button", { name: "Last 7 days" }).getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByRole("button", { name: /Audit date: Last 7 days/ })).toBeTruthy();
    await expectNoAxeViolations(document.body);
  });

  it("shows a custom range as dates when no preset matches", () => {
    render(<Range initial={{ from: "2026-11-02", to: "2026-11-09" }} />);
    const button = screen.getByRole("button", { name: /Audit date: 2026-11-02 to 2026-11-09/ });
    fireEvent.click(button);
    const pop = document.getElementById(button.getAttribute("aria-controls")!)!;
    fireEvent.change(within(pop).getByLabelText("From"), { target: { value: "2026-11-01" } });
    expect(screen.getByTestId("range").textContent).toBe("2026-11-01..2026-11-09");
  });
});

