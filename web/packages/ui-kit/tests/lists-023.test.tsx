import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ArchiveSwitch, Button, DataTable, Dialog, RecordStatus, SettingsSection, TextField } from "../src";
import { expectNoAxeViolations } from "./a11y";

type Row = { id: string; name: string };
const base = { caption: "Places", columns: [{ key: "name", header: "Name" }], getRowId: (r: Row) => r.id, page: 1, size: 20, total: 1, onChange: () => {} };
const rows: Row[] = [{ id: "a", name: "North" }];

function List({ archive = vi.fn() }: { archive?: () => void }) {
  const [editing, setEditing] = useState(false);
  return (
    <>
      <DataTable<Row>
        {...base}
        rows={rows}
        rowActions={(r) => (
          <>
            <Button aria-label={`Edit ${r.name}`} onClick={() => setEditing(true)}>
              Edit
            </Button>
            {null}
            <>
              <Button aria-label={`Archive ${r.name}`} onClick={archive}>
                Archive
              </Button>
            </>
          </>
        )}
      />
      {editing ? <Dialog open title="Edit North" onClose={() => setEditing(false)} /> : null}
    </>
  );
}

describe("row menu (023)", () => {
  it("puts two or more actions in a menu named after the row", async () => {
    const user = userEvent.setup();
    const archive = vi.fn();
    render(<List archive={archive} />);
    expect(screen.queryByRole("button", { name: "Edit North" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Actions for North" }));
    const menu = screen.getByRole("list", { name: "Actions for North" });
    expect(within(menu).getAllByRole("listitem")).toHaveLength(2);
    await expectNoAxeViolations(menu);
    await user.click(screen.getByRole("button", { name: "Archive North" }));
    expect(archive).toHaveBeenCalledOnce();
    expect(screen.queryByRole("list", { name: "Actions for North" })).toBeNull();
  });

  it("moves with the arrows, closes with Escape and gives focus back", async () => {
    const user = userEvent.setup();
    render(<List />);
    const trigger = screen.getByRole("button", { name: "Actions for North" });
    await user.click(trigger);
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Edit North" }));
    await user.keyboard("{ArrowDown}");
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Archive North" }));
    await user.keyboard("{ArrowDown}{Escape}");
    expect(document.activeElement).toBe(trigger);
    expect(trigger.getAttribute("aria-expanded")).toBe("false");
  });

  it("gives focus back when a scroll closes it", async () => {
    const user = userEvent.setup();
    render(<List />);
    const trigger = screen.getByRole("button", { name: "Actions for North" });
    await user.click(trigger);
    trigger.getBoundingClientRect = () => new DOMRect(0, -40, 32, 32);
    fireEvent.scroll(document);
    expect(trigger.getAttribute("aria-expanded")).toBe("false");
    expect(document.activeElement).toBe(trigger);
  });

  it("stays open when a scroll from before the click arrives late and the row has not moved", async () => {
    const user = userEvent.setup();
    render(<List />);
    const trigger = screen.getByRole("button", { name: "Actions for North" });
    await user.click(trigger);
    fireEvent.scroll(document);
    expect(trigger.getAttribute("aria-expanded")).toBe("true");
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Edit North" }));
  });

  it("closes with Escape when every action is disabled", async () => {
    const user = userEvent.setup();
    render(<DataTable<Row> {...base} rows={rows} rowActions={() => [<Button key="e" disabled>Edit</Button>, <Button key="a" disabled>Archive</Button>]} />);
    const trigger = screen.getByRole("button", { name: "Actions for North" });
    await user.click(trigger);
    expect(trigger.getAttribute("aria-expanded")).toBe("true");
    await user.keyboard("{Escape}");
    expect(trigger.getAttribute("aria-expanded")).toBe("false");
  });

  it("returns focus to the menu button after a dialog it opened closes", async () => {
    const user = userEvent.setup();
    render(<List />);
    const trigger = screen.getByRole("button", { name: "Actions for North" });
    await user.click(trigger);
    await user.click(screen.getByRole("button", { name: "Edit North" }));
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.activeElement).toBe(trigger);
  });

  it("closes on a click outside", async () => {
    const user = userEvent.setup();
    render(<List />);
    await user.click(screen.getByRole("button", { name: "Actions for North" }));
    await user.click(screen.getByText("North"));
    expect(screen.queryByRole("list", { name: "Actions for North" })).toBeNull();
  });

  it("leaves a single action, and a decision, as buttons", () => {
    const { rerender } = render(<DataTable<Row> {...base} rows={rows} rowActions={() => <Button>Restore</Button>} />);
    expect(screen.getByRole("button", { name: "Restore" })).toBeTruthy();
    rerender(
      <DataTable<Row>
        {...base}
        rows={rows}
        inlineActions
        rowActions={() => (
          <>
            <Button>Approve</Button>
            <Button>Refuse</Button>
          </>
        )}
      />,
    );
    expect(screen.getByRole("button", { name: "Approve" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Refuse" })).toBeTruthy();
  });
});

describe("list parts (023)", () => {
  it("switches between active and archived, and ignores the one already shown", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<ArchiveSwitch archived={false} onChange={onChange} />);
    const group = screen.getByRole("group", { name: "Status" });
    await user.click(within(group).getByRole("button", { name: "Active", pressed: true }));
    expect(onChange).not.toHaveBeenCalled();
    await user.click(within(group).getByRole("button", { name: "Archived", pressed: false }));
    expect(onChange).toHaveBeenCalledWith(true);
  });

  it("hides the paging controls when every row fits on the shortest page", () => {
    render(<DataTable<Row> {...base} rows={rows} />);
    expect(screen.queryByRole("navigation")).toBeNull();
  });

  it("says a record's state in words", () => {
    render(<RecordStatus archived />);
    expect(screen.getByText("Archived").className).toContain("ga-status");
  });

  it("names a settings section, and turns its fields off together", async () => {
    const { container } = render(
      <SettingsSection title="Photos" help="How photos are kept." disabled>
        <TextField label="Stamp" />
      </SettingsSection>,
    );
    expect(screen.getByRole("group", { name: "Photos" })).toBeTruthy();
    expect(screen.getByLabelText("Stamp").matches(":disabled")).toBe(true);
    await expectNoAxeViolations(container);
  });
});

describe("List or grid", () => {
  beforeEach(() => localStorage.clear());

  it("switches to cards, keeps the rows and remembers the choice for that list only", async () => {
    const user = userEvent.setup();
    const { container, unmount } = render(<DataTable<Row> {...base} rows={rows} />);
    expect(screen.getByRole("button", { name: "List" }).getAttribute("aria-pressed")).toBe("true");
    await user.click(screen.getByRole("button", { name: "Grid" }));
    expect(container.querySelector(".ga-data-table--grid")).toBeTruthy();
    expect(screen.getByRole("cell", { name: "North" })).toBeTruthy();
    await expectNoAxeViolations(container);
    unmount();

    render(<DataTable<Row> {...base} rows={rows} />);
    expect(screen.getByRole("button", { name: "Grid" }).getAttribute("aria-pressed")).toBe("true");
    render(<DataTable<Row> {...base} caption="People" rows={rows} />);
    expect(screen.getAllByRole("button", { name: "Grid" })[1]!.getAttribute("aria-pressed")).toBe("false");
  });

  it("offers no switch on an empty list or when turned off, and survives a broken saved value", () => {
    localStorage.setItem("ga.views", "{broken");
    const { rerender } = render(<DataTable<Row> {...base} rows={[]} />);
    expect(screen.queryByRole("group", { name: "Layout" })).toBeNull();
    rerender(<DataTable<Row> {...base} rows={rows} views={false} />);
    expect(screen.queryByRole("group", { name: "Layout" })).toBeNull();
    rerender(<DataTable<Row> {...base} rows={rows} />);
    expect(screen.getByRole("button", { name: "List" }).getAttribute("aria-pressed")).toBe("true");
  });
});
