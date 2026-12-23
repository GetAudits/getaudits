// 018 T2 (FR-018-02 to 04): page header More menu, date range presets, More filters with Apply
// and Clear, and the phone Filters sheet.
import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FilterBar, FilterButton, PageHeader, TextField } from "../src";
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
