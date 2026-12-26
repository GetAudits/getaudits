import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  DataTable,
  DateTimeText,
  FilterBar,
  Pagination,
  SearchBox,
  TextField,
  formatDate,
  formatInZone,
  setDateFormat,
  type Column,
} from "../src";
import { expectNoAxeViolations } from "./a11y";

type Company = { id: string; name: string; code: string };

const rows: Company[] = [
  { id: "a".repeat(32), name: "North Ltd", code: "C-001" },
  { id: "b".repeat(32), name: "South Ltd", code: "C-002" },
];

const columns: Column<Company>[] = [
  { key: "name", header: "Name", sortable: true },
  { key: "code", header: "Code" },
];

function table(props: Partial<Parameters<typeof DataTable<Company>>[0]> = {}) {
  const onChange = vi.fn();
  const utils = render(
    <DataTable<Company>
      caption="Companies"
      columns={columns}
      rows={rows}
      getRowId={(r) => r.id}
      page={2}
      size={20}
      total={45}
      onChange={onChange}
      {...props}
    />,
  );
  return { ...utils, onChange };
}

describe("DataTable", () => {
  it("renders rows as given, without sorting or slicing them", () => {
    table({ rows: [rows[1]!, rows[0]!] });
    const body = screen.getAllByRole("row").slice(1);
    expect(body.map((r) => within(r).getAllByRole("cell")[0]!.textContent)).toEqual([
      "South Ltd",
      "North Ltd",
    ]);
    expect(screen.getByRole("table", { name: "Companies" })).toBeTruthy();
  });

  it("calls onChange for paging, keeping size and sort", async () => {
    const user = userEvent.setup();
    const sort = { key: "name", direction: "asc" as const };
    const { onChange } = table({ sort });
    await user.click(screen.getByRole("button", { name: "Next" }));
    expect(onChange).toHaveBeenLastCalledWith({ page: 3, size: 20, sort });
    await user.click(screen.getByRole("button", { name: "Previous" }));
    expect(onChange).toHaveBeenLastCalledWith({ page: 1, size: 20, sort });
    await user.selectOptions(screen.getByLabelText("Rows per page"), "50");
    expect(onChange).toHaveBeenLastCalledWith({ page: 1, size: 50, sort });
  });

  it("sorts from the keyboard, back to page 1, and shows aria-sort", async () => {
    const user = userEvent.setup();
    const { onChange, rerender } = table();
    const header = screen.getByRole("columnheader", { name: /Name/ });
    expect(header.getAttribute("aria-sort")).toBe("none");
    expect(screen.getByRole("columnheader", { name: "Code" }).getAttribute("aria-sort")).toBeNull();
    screen.getByRole("button", { name: /Name/ }).focus();
    await user.keyboard("{Enter}");
    expect(onChange).toHaveBeenLastCalledWith({ page: 1, size: 20, sort: { key: "name", direction: "asc" } });
    rerender(
      <DataTable<Company>
        caption="Companies"
        columns={columns}
        rows={rows}
        getRowId={(r) => r.id}
        page={1}
        size={20}
        total={45}
        sort={{ key: "name", direction: "asc" }}
        onChange={onChange}
      />,
    );
    expect(screen.getByRole("columnheader", { name: /Name/ }).getAttribute("aria-sort")).toBe("ascending");
    await user.keyboard(" ");
    expect(onChange).toHaveBeenLastCalledWith({ page: 1, size: 20, sort: { key: "name", direction: "desc" } });
  });

  it("shows the empty state, the loading state and row actions", () => {
    const { rerender, onChange } = table({ rows: [], total: 0, emptyState: "No companies yet" });
    expect(screen.getByText("No companies yet")).toBeTruthy();
    rerender(
      <DataTable<Company>
        caption="Companies"
        columns={columns}
        rows={rows}
        getRowId={(r) => r.id}
        page={1}
        size={20}
        total={2}
        loading
        onChange={onChange}
        rowActions={(r) => <button>Edit {r.name}</button>}
      />,
    );
    expect(screen.getByRole("table").getAttribute("aria-busy")).toBe("true");
    expect(screen.getByRole("status").textContent).toBe("Loading companies");
    expect(screen.getByRole("button", { name: "Edit North Ltd" })).toBeTruthy();
  });

  it("has no axe violations", async () => {
    const { container } = table({
      filters: (
        <FilterBar activeCount={1} onClear={() => {}}>
          <TextField label="Code" />
        </FilterBar>
      ),
      rowActions: (r) => <button>Edit {r.name}</button>,
    });
    await expectNoAxeViolations(container);
  });
});

describe("Pagination", () => {
  it("shows no page buttons when there is one page, only the size", () => {
    render(<Pagination page={1} size={50} total={15} onChange={() => {}} />);
    expect(screen.getByLabelText("Rows per page")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Next" })).toBeNull();
  });

  it("goes to the last page there is when the list gets shorter, once the load is done", () => {
    const onChange = vi.fn();
    const { rerender } = render(<Pagination page={3} size={20} total={45} onChange={onChange} />);
    rerender(<Pagination page={3} size={20} total={40} onChange={onChange} disabled />);
    expect(onChange).not.toHaveBeenCalled();
    rerender(<Pagination page={3} size={20} total={40} onChange={onChange} />);
    expect(onChange.mock.calls).toEqual([[2, 20]]);
  });

  it("summarises and disables at the edges", () => {
    render(<Pagination page={1} size={20} total={45} onChange={() => {}} />);
    expect(screen.getByText("Showing 1 to 20 of 45")).toBeTruthy();
    expect(screen.getByText("Page 1 of 3")).toBeTruthy();
    expect((screen.getByRole("button", { name: "Previous" }) as HTMLButtonElement).disabled).toBe(true);
    expect((screen.getByRole("button", { name: "First" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("goes to the last page and handles no results", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    const { rerender } = render(<Pagination page={1} size={20} total={45} onChange={onChange} />);
    await user.click(screen.getByRole("button", { name: "Last" }));
    expect(onChange).toHaveBeenCalledWith(3, 20);
    rerender(<Pagination page={1} size={20} total={0} onChange={onChange} />);
    // With nothing to page through there are no paging controls at all (014 T4, 023).
    expect(screen.queryByRole("navigation")).toBeNull();
  });
});

describe("SearchBox", () => {
  afterEach(() => vi.useRealTimers());

  it("shows its hidden label as the hint, so the box is never blank (014 T4)", () => {
    render(<SearchBox label="Search companies" onSearch={() => {}} />);
    expect(screen.getByRole("searchbox", { name: "Search companies" }).getAttribute("placeholder")).toBe("Search companies");
  });

  it("keeps a given hint, and adds none when the label shows", () => {
    const { unmount } = render(<SearchBox label="Search" placeholder="Name or code" onSearch={() => {}} />);
    expect(screen.getByRole("searchbox").getAttribute("placeholder")).toBe("Name or code");
    unmount();
    render(<SearchBox label="Search" showLabel onSearch={() => {}} />);
    expect(screen.getByRole("searchbox").hasAttribute("placeholder")).toBe(false);
  });

  it("searches after a pause, once per distinct value", () => {
    vi.useFakeTimers();
    const onSearch = vi.fn();
    render(<SearchBox label="Search companies" onSearch={onSearch} />);
    const box = screen.getByRole("searchbox", { name: "Search companies" });
    fireEvent.change(box, { target: { value: "nor" } });
    fireEvent.change(box, { target: { value: "north" } });
    expect(onSearch).not.toHaveBeenCalled();
    act(() => vi.advanceTimersByTime(300));
    expect(onSearch).toHaveBeenCalledTimes(1);
    expect(onSearch).toHaveBeenCalledWith("north");
  });

  it("searches at once on Enter and clears on Escape", async () => {
    const user = userEvent.setup();
    const onSearch = vi.fn();
    render(<SearchBox label="Search" onSearch={onSearch} debounceMs={10_000} />);
    const box = screen.getByRole("searchbox", { name: "Search" });
    await user.type(box, " north {Enter}");
    expect(onSearch).toHaveBeenLastCalledWith("north");
    await user.keyboard("{Escape}");
    expect(onSearch).toHaveBeenLastCalledWith("");
    expect((box as HTMLInputElement).value).toBe("");
  });

  it("filter bar is a labelled search region with a clear button", async () => {
    const user = userEvent.setup();
    const onClear = vi.fn();
    render(
      <FilterBar activeCount={2} onClear={onClear}>
        <SearchBox label="Search" onSearch={() => {}} />
      </FilterBar>,
    );
    expect(screen.getByRole("search", { name: "Filters" })).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Clear filters (2)" }));
    expect(onClear).toHaveBeenCalledTimes(1);
  });
});

describe("DateTimeText", () => {
  const nineUtc = "2026-12-18T09:00:00Z";

  it("shows 09:00 UTC as 14:30 in Asia/Kolkata", () => {
    render(<DateTimeText value={nineUtc} timeZone="Asia/Kolkata" />);
    const time = document.querySelector("time")!;
    expect(time.textContent).toContain("14:30");
    expect(time.textContent).toContain("GMT+5:30");
    expect(time.getAttribute("dateTime")).toBe("2026-12-18T09:00:00.000Z");
  });

  it("shows 09:00 UTC as 09:00 in London winter and 10:00 in London summer", () => {
    expect(formatInZone("2026-12-18T09:00:00Z", "Europe/London")!.text).toContain("09:00");
    expect(formatInZone("2026-12-18T09:00:00Z", "Europe/London")!.zoneName).toBe("GMT");
    expect(formatInZone("2026-07-01T09:00:00Z", "Europe/London")!.text).toContain("10:00");
    expect(formatInZone("2026-07-01T09:00:00Z", "Europe/London")!.zoneName).toBe("BST");
  });

  it("refuses a time with no zone and falls back to UTC for an unknown zone", () => {
    expect(formatInZone("2026-12-18T09:00:00", "Europe/London")).toBeNull();
    render(<DateTimeText value="2026-12-18 09:00" timeZone="Europe/London" />);
    expect(screen.getByText("Invalid date")).toBeTruthy();
    const fallback = formatInZone(nineUtc, "Mars/Base")!;
    expect(fallback.timeZone).toBe("UTC");
    expect(fallback.text).toContain("09:00");
  });

  it("accepts an offset and a Date", () => {
    expect(formatInZone("2026-12-18T14:30:00+05:30", "UTC")!.text).toContain("09:00");
    expect(formatInZone(new Date(nineUtc), "Asia/Kolkata")!.text).toContain("14:30");
  });
});

describe("tenant date format (009 T17; FR-009-20)", () => {
  it("writes instants in each of the four formats in the record's zone", () => {
    const at = "2027-01-06T09:00:00Z";
    expect(formatInZone(at, "Asia/Kolkata")?.text).toBe("6 Jan 2027, 14:30");
    expect(formatInZone(at, "Asia/Kolkata", "DD/MM/YYYY")?.text).toBe("06/01/2027, 14:30");
    expect(formatInZone(at, "Asia/Kolkata", "MM/DD/YYYY")?.text).toBe("01/06/2027, 14:30");
    expect(formatInZone(at, "Asia/Kolkata", "YYYY-MM-DD")?.text).toBe("2027-01-06, 14:30");
  });

  it("writes calendar dates without moving them across a day", () => {
    expect(formatDate("2027-01-06")).toBe("6 Jan 2027");
    // Date-shaped but no calendar day: shown as given, never a thrown RangeError (CodeAnt on #417).
    expect(formatDate("2027-13-01")).toBe("2027-13-01");
    expect(formatDate("2027-01-06", "DD/MM/YYYY")).toBe("06/01/2027");
    expect(formatDate("2027-01-06", "MM/DD/YYYY", "Pacific/Kiritimati")).toBe("01/06/2027");
    expect(formatDate("2027-01-06T23:30:00Z", "YYYY-MM-DD", "Asia/Kolkata")).toBe("2027-01-07");
    expect(formatDate("not a date", "YYYY-MM-DD")).toBe("not a date");
  });

  it("shows DateTimeText and default dates in the format the host set", () => {
    setDateFormat("DD/MM/YYYY");
    try {
      render(<DateTimeText value="2027-01-06T09:00:00Z" timeZone="Europe/London" />);
      expect(screen.getByText(/06\/01\/2027, 09:00/)).toBeTruthy();
      expect(formatDate("2027-01-06")).toBe("06/01/2027");
    } finally {
      setDateFormat(undefined);
    }
    expect(formatDate("2027-01-06")).toBe("6 Jan 2027");
  });
});
