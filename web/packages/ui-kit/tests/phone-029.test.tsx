import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Button, DataTable, SearchBox, type Column, type SortState } from "../src";
import menu from "../src/menu.css?raw";
import phone from "../src/phone.css?raw";

type Row = { id: string; name: string; date: string };
const COLUMNS: Column<Row>[] = [
  { key: "name", header: "Name", sortable: true },
  { key: "date", header: "Date", sortable: true },
  { key: "id", header: "Code" },
];
const ROWS: Row[] = [{ id: "a", name: "Kitchen", date: "2026-12-25" }];

function onPhone(yes: boolean): void {
  vi.stubGlobal("matchMedia", (query: string) => ({ matches: yes, media: query, addEventListener: () => {}, removeEventListener: () => {} }));
}

function table(sort: SortState, onChange = vi.fn()) {
  render(
    <DataTable
      caption="Audits"
      columns={COLUMNS}
      rows={ROWS}
      getRowId={(r) => r.id}
      page={3}
      size={20}
      total={90}
      sort={sort}
      onChange={onChange}
      rowActions={() => (
        <>
          <Button>Edit</Button>
          <Button>Archive</Button>
        </>
      )}
    />,
  );
  return onChange;
}

afterEach(() => vi.unstubAllGlobals());

describe("a list on a phone (029)", () => {
  it("sorts with one control, back on page 1, instead of a row of headings", async () => {
    onPhone(true);
    const onChange = table({ key: "date", direction: "desc" });
    expect(screen.queryByRole("button", { name: /^Date/ })).toBeNull();
    const by = screen.getByRole("combobox", { name: "Sort by" });
    expect((by as HTMLSelectElement).value).toBe("date");
    await userEvent.selectOptions(by, "name");
    expect(onChange).toHaveBeenLastCalledWith({ page: 1, size: 20, sort: { key: "name", direction: "desc" } });
    await userEvent.click(screen.getByRole("button", { name: /Highest first/ }));
    expect(onChange).toHaveBeenLastCalledWith({ page: 1, size: 20, sort: { key: "date", direction: "asc" } });
  });

  it("cannot turn round an order that is not chosen yet", () => {
    onPhone(true);
    table(null);
    expect((screen.getByRole("button", { name: "Choose what to sort by first" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("keeps the headings on a wider screen", () => {
    onPhone(false);
    table(null);
    expect(screen.getByRole("button", { name: /^Date/ })).toBeTruthy();
    expect(screen.queryByRole("combobox", { name: "Sort by" })).toBeNull();
  });

  it("closes a row's menu with a tap beside it", async () => {
    onPhone(true);
    table(null);
    await userEvent.click(screen.getByRole("button", { name: "Actions for Kitchen" }));
    expect(screen.getByRole("list", { name: "Actions for Kitchen" })).toBeTruthy();
    const beside = document.querySelector(".ga-row-menu__scrim")!;
    fireEvent.mouseDown(beside);
    fireEvent.click(beside);
    expect(screen.queryByRole("list", { name: "Actions for Kitchen" })).toBeNull();
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Actions for Kitchen" }));
  });
});

describe("a search box (029)", () => {
  const box = () => render(<SearchBox label="Search action no., title, checklist or location" onSearch={() => {}} />);

  it("says only Search on a phone, and still tells a screen reader what it searches", () => {
    onPhone(true);
    box();
    expect(screen.getByRole("searchbox", { name: /action no\., title/ })).toHaveProperty("placeholder", "Search");
  });

  it("says what it searches on a wider screen", () => {
    onPhone(false);
    box();
    expect((screen.getByRole("searchbox") as HTMLInputElement).placeholder).toContain("action no.");
  });
});

describe("phone styles (029)", () => {
  it("give each menu area the width its own label needs", () => {
    expect(menu).toMatch(/\.ga-menu__areas > li \{\s*flex: 1 0 auto;/);
  });

  it("apply to phones only", () => {
    expect(phone.replace(/\/\*[\s\S]*?\*\//g, "").trim()).toMatch(/^@media \(max-width: 48rem\) \{/);
    expect(phone.match(/@media/g)).toHaveLength(1);
  });
});
