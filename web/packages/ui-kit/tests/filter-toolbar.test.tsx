// 014 T8 (FR-014-06, AC-014-04): the filter toolbar, filter buttons with a popover, chips and "Clear all".
import { fireEvent, render, screen, within } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { FilterBar, FilterButton, SearchBox, SelectField, TextField, type FilterChip } from "../src";
import { expectNoAxeViolations } from "./a11y";

type Row = { name: string; status: string; site: string };
const ROWS: Row[] = [
  { name: "Kitchen check", status: "open", site: "north" },
  { name: "Fire doors", status: "open", site: "south" },
  { name: "Cold store", status: "closed", site: "north" },
];
const STATUS = [
  { value: "open", label: "Open" },
  { value: "closed", label: "Closed" },
];
const SITE = [
  { value: "north", label: "North" },
  { value: "south", label: "South" },
];

function List() {
  const [status, setStatus] = useState("");
  const [site, setSite] = useState("");
  const rows = ROWS.filter((r) => (!status || r.status === status) && (!site || r.site === site));
  const chips: FilterChip[] = [];
  if (status) chips.push({ key: "status", label: `Status: ${STATUS.find((o) => o.value === status)!.label}`, onRemove: () => setStatus("") });
  if (site) chips.push({ key: "site", label: `Site: ${SITE.find((o) => o.value === site)!.label}`, onRemove: () => setSite("") });
  return (
    <>
      <FilterBar
        search={<SearchBox label="Search audits" onSearch={() => {}} />}
        chips={chips}
        onClear={() => {
          setStatus("");
          setSite("");
        }}
        resultCount={rows.length}
        resultLabel={(n) => `${n} audits`}
        more={<TextField label="Report no." />}
      >
        <FilterButton label="Status" summary={STATUS.find((o) => o.value === status)?.label}>
          <SelectField label="Status" placeholder="Any status" value={status} options={STATUS} onChange={(e) => setStatus(e.target.value)} />
        </FilterButton>
        <FilterButton label="Site" summary={SITE.find((o) => o.value === site)?.label}>
          <SelectField label="Site" placeholder="Any site" value={site} options={SITE} onChange={(e) => setSite(e.target.value)} />
        </FilterButton>
      </FilterBar>
      <ul aria-label="Audits">
        {rows.map((r) => (
          <li key={r.name}>{r.name}</li>
        ))}
      </ul>
    </>
  );
}

/** The popover a filter button controls. */
function popOf(button: HTMLElement): HTMLElement {
  return document.getElementById(button.getAttribute("aria-controls")!)!;
}

function pick(button: string, field: string, value: string) {
  const trigger = screen.getByRole("button", { name: button });
  fireEvent.click(trigger);
  const pop = popOf(trigger);
  fireEvent.change(within(pop).getByLabelText(field), { target: { value } });
  fireEvent.click(within(pop).getByRole("button", { name: "Done" }));
}

const listed = () => within(screen.getByRole("list", { name: "Audits" })).getAllByRole("listitem").length;

describe("filter toolbar (AC-014-04)", () => {
  it("shows a chip per filter, removes one at a time, and clears all", () => {
    render(<List />);
    expect(screen.getByRole("status").textContent).toBe("3 audits");

    pick("Status", "Status", "open");
    pick("Site", "Site", "north");
    const chips = within(screen.getByRole("list", { name: "Applied filters" })).getAllByRole("listitem");
    expect(chips.map((c) => c.textContent)).toEqual(["Status: Open", "Site: North"]);
    expect(listed()).toBe(1);
    expect(screen.getByRole("status").textContent).toBe("1 audits");

    fireEvent.click(screen.getByRole("button", { name: "Remove filter Site: North" }));
    expect(screen.queryByRole("button", { name: "Remove filter Site: North" })).toBeNull();
    expect(screen.getByRole("button", { name: "Remove filter Status: Open" })).toBeTruthy();
    expect(listed()).toBe(2);

    pick("Site", "Site", "south");
    expect(screen.getByRole("button", { name: "Remove filter Site: South" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Clear all" }));
    expect(screen.queryByRole("list", { name: "Applied filters" })).toBeNull();
    expect(listed()).toBe(3);
  });

  it("puts search first and shows the value set on the filter button", () => {
    render(<List />);
    const search = screen.getByRole("search", { name: "Filters" });
    expect(search.querySelector(".ga-filter-bar__row")!.firstElementChild!.className).toBe("ga-filter-bar__search");
    pick("Status", "Status", "closed");
    const trigger = screen.getByRole("button", { name: "Status: Closed" });
    expect(trigger.getAttribute("data-active")).toBe("true");
    expect(trigger.getAttribute("aria-expanded")).toBe("false");
  });

  it("opens a popover that takes focus, closes on Escape and returns focus", () => {
    render(<List />);
    const trigger = screen.getByRole("button", { name: "Status" });
    fireEvent.click(trigger);
    expect(trigger.getAttribute("aria-expanded")).toBe("true");
    const pop = popOf(trigger);
    expect(pop.hidden).toBe(false);
    expect(document.activeElement).toBe(within(pop).getByLabelText("Status"));
    fireEvent.keyDown(document.activeElement!, { key: "Escape" });
    expect(pop.hidden).toBe(true);
    expect(document.activeElement).toBe(trigger);
  });

  it("closes the popover on a click outside", () => {
    render(<List />);
    const trigger = screen.getByRole("button", { name: "Site" });
    fireEvent.click(trigger);
    expect(popOf(trigger).hidden).toBe(false);
    fireEvent.mouseDown(document.body);
    expect(popOf(trigger).hidden).toBe(true);
  });

  it("keeps rarely used filters in a More filters panel", () => {
    render(<List />);
    const more = screen.getByRole("button", { name: "More filters" });
    expect(more.getAttribute("aria-expanded")).toBe("false");
    fireEvent.click(more);
    expect(more.getAttribute("aria-expanded")).toBe("true");
    expect(screen.getByLabelText("Report no.").closest("[hidden]")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Done" }));
    expect(screen.getByLabelText("Report no.").closest("[hidden]")).toBeTruthy();
    expect(document.activeElement).toBe(more);
  });

  it("keeps text typed in a closed popover", () => {
    render(
      <FilterBar>
        <FilterButton label="Code">
          <TextField label="Site code" defaultValue="" />
        </FilterButton>
      </FilterBar>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Code" }));
    fireEvent.change(screen.getByLabelText("Site code"), { target: { value: "A12" } });
    fireEvent.keyDown(screen.getByLabelText("Site code"), { key: "Escape" });
    fireEvent.click(screen.getByRole("button", { name: "Code" }));
    expect((screen.getByLabelText("Site code") as HTMLInputElement).value).toBe("A12");
  });

  it("renders older callers as before: controls and Clear filters (n), no chips", () => {
    render(
      <FilterBar activeCount={2} onClear={() => {}}>
        <TextField label="Code" />
      </FilterBar>,
    );
    expect(screen.getByRole("button", { name: "Clear filters (2)" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Clear all" })).toBeNull();
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("has no axe violations with filters set and a popover open", async () => {
    const { container } = render(<List />);
    pick("Status", "Status", "open");
    fireEvent.click(screen.getByRole("button", { name: "Site" }));
    await expectNoAxeViolations(container);
  });
});

describe("filter toolbar styles", () => {
  it("hides a closed popover even though it lays out as a grid", async () => {
    const { readFileSync } = await import("node:fs");
    const css = readFileSync("src/kit.css", "utf8");
    expect(css).toMatch(/\.ga-filter-button__pop\[hidden\]\s*\{\s*display:\s*none;/);
  });
});

describe("filter summaries", () => {
  it("names the chosen option and a range", async () => {
    const { choiceLabel, rangeLabel } = await import("../src");
    expect(choiceLabel(STATUS, "open")).toBe("Open");
    expect(choiceLabel(STATUS, "")).toBeUndefined();
    expect(choiceLabel(STATUS, "gone")).toBe("gone");
    expect(rangeLabel("1", "5")).toBe("1 to 5");
    expect(rangeLabel("1", "")).toBe("from 1");
    expect(rangeLabel(undefined, "5", (v) => `${v}%`)).toBe("up to 5%");
    expect(rangeLabel("", "")).toBeUndefined();
  });
});

describe("FilterSelect", () => {
  it("wraps one select in a filter button and names the choice", async () => {
    const { FilterSelect } = await import("../src");
    function One() {
      const [v, setV] = useState("all");
      return (
        <FilterBar>
          <FilterSelect label="Scope" unsetValue="all" value={v} options={[{ value: "all", label: "All" }, ...SITE]} onChange={(e) => setV(e.target.value)} />
        </FilterBar>
      );
    }
    render(<One />);
    const trigger = screen.getByRole("button", { name: "Scope" });
    expect(trigger.getAttribute("data-active")).toBeNull();
    fireEvent.click(trigger);
    fireEvent.change(within(popOf(trigger)).getByRole("combobox", { name: "Scope" }), { target: { value: "south" } });
    expect(screen.getByRole("button", { name: "Scope: South" }).getAttribute("data-active")).toBe("true");
  });
});
