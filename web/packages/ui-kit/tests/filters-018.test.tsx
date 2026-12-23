// 018 T2 (FR-018-02 to 04): page header More menu, date range presets, More filters with Apply
// and Clear, and the phone Filters sheet.
import { fireEvent, render, screen, within } from "@testing-library/react";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DateRangeFilter, FilterBar, FilterButton, PageHeader, presetRange, TextField, type DateRange } from "../src";
import { expectNoAxeViolations } from "./a11y";

const realMatchMedia = window.matchMedia;

function narrow(on: boolean) {
  window.matchMedia = ((query: string) => ({
    matches: on && query.includes("max-width"),
    media: query,
    addEventListener: () => {},
    removeEventListener: () => {},
  })) as unknown as typeof window.matchMedia;
}

afterEach(() => {
  window.matchMedia = realMatchMedia;
});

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

describe("FilterBar More filters", () => {
  it("applies and clears from the panel, and focus returns to its button", () => {
    narrow(false);
    const onApply = vi.fn();
    const onClearMore = vi.fn();
    render(
      <FilterBar more={<TextField label="Tag" />} moreCount={1} onApply={onApply} onClearMore={onClearMore}>
        <FilterButton label="Status">
          <TextField label="Status" />
        </FilterButton>
      </FilterBar>,
    );
    const more = screen.getByRole("button", { name: "More filters (1)" });
    fireEvent.click(more);
    const panel = screen.getByRole("complementary", { name: "More filters" });
    fireEvent.click(within(panel).getByRole("button", { name: "Clear" }));
    expect(onClearMore).toHaveBeenCalledTimes(1);
    fireEvent.click(within(panel).getByRole("button", { name: "Apply" }));
    expect(onApply).toHaveBeenCalledTimes(1);
    expect(more.getAttribute("aria-expanded")).toBe("false");
    expect(document.activeElement).toBe(more);
  });
});

describe("FilterBar on a phone", () => {
  it("shows one Filters button that opens every filter in a sheet", async () => {
    narrow(true);
    const onApply = vi.fn();
    const onClear = vi.fn();
    render(
      <main>
      <FilterBar
        search={<TextField label="Search" />}
        more={<TextField label="Tag" />}
        chips={[{ key: "s", label: "Status: Open", onRemove: () => {} }]}
        onApply={onApply}
        onClear={onClear}
      >
        <FilterButton label="Status" summary="Open">
          <TextField label="Status value" />
        </FilterButton>
      </FilterBar>
      </main>,
    );
    expect(screen.getByLabelText("Search")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /^Status/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /More filters/ })).toBeNull();
    const open = screen.getByRole("button", { name: "Filters (1)" });
    open.focus(); // a browser focuses a clicked button; jsdom does not
    fireEvent.click(open);
    const sheet = screen.getByRole("dialog", { name: "Filters" });
    expect(within(sheet).getByRole("button", { name: /Status: Open/ })).toBeTruthy();
    expect(within(sheet).getByLabelText("Tag")).toBeTruthy();
    await expectNoAxeViolations(document.body);
    fireEvent.click(within(sheet).getByRole("button", { name: "Clear all" }));
    expect(onClear).toHaveBeenCalledTimes(1);
    fireEvent.click(within(sheet).getByRole("button", { name: "Apply" }));
    expect(onApply).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.activeElement).toBe(open);
  });
});

describe("PageHeader More menu", () => {
  it("lists the less used actions, runs one and returns focus", async () => {
    const onExport = vi.fn();
    render(
      <main>
        <PageHeader
          title="Trends"
          actions={<button type="button">New</button>}
          more={[
            { label: "Export", onSelect: onExport },
            { label: "Print", onSelect: () => {}, disabled: true },
          ]}
        />
      </main>,
    );
    const more = screen.getByRole("button", { name: "More actions" });
    expect(more.getAttribute("aria-expanded")).toBe("false");
    fireEvent.click(more);
    expect(more.getAttribute("aria-expanded")).toBe("true");
    expect((screen.getByRole("button", { name: "Print" }) as HTMLButtonElement).disabled).toBe(true);
    await expectNoAxeViolations(document.body);
    fireEvent.click(screen.getByRole("button", { name: "Export" }));
    expect(onExport).toHaveBeenCalledTimes(1);
    expect(more.getAttribute("aria-expanded")).toBe("false");
    expect(document.activeElement).toBe(more);
    fireEvent.click(more);
    fireEvent.keyDown(screen.getByRole("button", { name: "Export" }), { key: "Escape" });
    expect(more.getAttribute("aria-expanded")).toBe("false");
  });

  it("shows no More button when the list is empty", () => {
    render(<PageHeader title="Trends" more={[]} />);
    expect(screen.queryByRole("button", { name: "More actions" })).toBeNull();
  });
});

describe("FilterButton onClose", () => {
  it("is called once each time the popover closes", () => {
    const onClose = vi.fn();
    render(
      <main>
        <FilterButton label="Status" onClose={onClose}>
          <TextField label="Status value" />
        </FilterButton>
      </main>,
    );
    const button = screen.getByRole("button", { name: "Status" });
    expect(onClose).not.toHaveBeenCalled();
    fireEvent.click(button);
    fireEvent.keyDown(screen.getByLabelText("Status value"), { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);
    fireEvent.click(button);
    fireEvent.click(screen.getByRole("button", { name: "Done" }));
    expect(onClose).toHaveBeenCalledTimes(2);
  });
});
