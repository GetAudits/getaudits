import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ColumnChooser, Stepper, TreeView, downloadCsv, toCsv, type TreeNode } from "../src";
import { expectNoAxeViolations } from "./a11y";

describe("Stepper", () => {
  const steps = ["Details", "Feature access", "Data access", "Review and save"];

  it("marks the current step and lets the user go back to a done step only", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    const { container } = render(<Stepper steps={steps} current={2} onSelect={onSelect} />);
    expect(screen.getByText("Data access").closest("li")?.getAttribute("aria-current")).toBe("step");
    await user.click(screen.getByRole("button", { name: /Details/ }));
    expect(onSelect).toHaveBeenCalledWith(0);
    expect(screen.queryByRole("button", { name: /Review and save/ })).toBeNull();
    await expectNoAxeViolations(container);
  });
});

describe("TreeView", () => {
  const nodes: TreeNode[] = [
    {
      id: "root",
      label: "Global",
      children: [
        { id: "eu", label: "Europe", children: [{ id: "uk", label: "United Kingdom" }] },
        { id: "asia", label: "Asia" },
      ],
    },
  ];

  function Harness() {
    const [selected, setSelected] = useState<string | null>(null);
    return (
      <>
        <TreeView label="Hierarchy" nodes={nodes} selectedId={selected} onSelect={setSelected} />
        <p>Selected: {selected ?? "none"}</p>
      </>
    );
  }

  it("is a tree with expandable items and keyboard movement", async () => {
    const user = userEvent.setup();
    const { container } = render(<Harness />);
    expect(screen.getByRole("tree", { name: "Hierarchy" })).toBeTruthy();
    const root = screen.getByRole("treeitem", { name: /Global/ });
    expect(root.getAttribute("aria-expanded")).toBe("true");
    expect(screen.queryByRole("treeitem", { name: /United Kingdom/ })).toBeNull();

    root.focus();
    await user.keyboard("{ArrowDown}");
    expect(document.activeElement).toBe(screen.getByRole("treeitem", { name: /Europe/ }));
    await user.keyboard("{ArrowRight}");
    expect(screen.getByRole("treeitem", { name: /Europe/ }).getAttribute("aria-expanded")).toBe("true");
    await user.keyboard("{ArrowDown}");
    expect(document.activeElement).toBe(screen.getByRole("treeitem", { name: /United Kingdom/ }));
    await user.keyboard("{Enter}");
    expect(screen.getByText("Selected: uk")).toBeTruthy();
    await user.keyboard("{ArrowLeft}");
    expect(document.activeElement).toBe(screen.getByRole("treeitem", { name: /Europe/ }));
    await user.keyboard("{ArrowLeft}");
    expect(screen.queryByRole("treeitem", { name: /United Kingdom/ })).toBeNull();
    await expectNoAxeViolations(container);
  });

  it("uses one tab stop", () => {
    render(<Harness />);
    const stops = screen.getAllByRole("treeitem").filter((el) => el.tabIndex === 0);
    expect(stops).toHaveLength(1);
  });
});

describe("ColumnChooser", () => {
  const columns = [
    { key: "user", label: "User", locked: true },
    { key: "status", label: "Status" },
    { key: "expiry", label: "Expiry" },
  ];

  function Harness() {
    const [visible, setVisible] = useState(["user", "status", "expiry"]);
    return (
      <>
        <ColumnChooser columns={columns} visible={visible} onChange={setVisible} />
        <p>Visible: {visible.join(",")}</p>
      </>
    );
  }

  it("shows and hides columns; locked columns stay; Escape closes", async () => {
    const user = userEvent.setup();
    const { container } = render(<Harness />);
    const toggle = screen.getByRole("button", { name: "Columns" });
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    await user.click(toggle);
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    await user.click(screen.getByLabelText("Expiry"));
    expect(screen.getByText("Visible: user,status")).toBeTruthy();
    expect((screen.getByLabelText("User") as HTMLInputElement).disabled).toBe(true);
    await expectNoAxeViolations(container);
    await user.keyboard("{Escape}");
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    expect(document.activeElement).toBe(toggle);
  });
});

describe("CSV", () => {
  afterEach(() => vi.restoreAllMocks());

  it("quotes commas, quotes and new lines, and guards against formulas", () => {
    const text = toCsv(
      ["Name", "Note"],
      [
        ["Plain", "a,b"],
        ['Say "hi"', "line\nbreak"],
        ["=SUM(A1)", "+1"],
      ],
    );
    expect(text).toBe(
      'Name,Note\r\nPlain,"a,b"\r\n"Say ""hi""","line\nbreak"\r\n\'=SUM(A1),\'+1\r\n',
    );
  });

  it("downloads a file with the given name", () => {
    const createUrl = vi.fn(() => "blob:test");
    const revokeUrl = vi.fn();
    Object.assign(URL, { createObjectURL: createUrl, revokeObjectURL: revokeUrl });
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    downloadCsv("access.csv", ["A"], [["1"]]);
    expect(createUrl).toHaveBeenCalledOnce();
    expect(click).toHaveBeenCalledOnce();
    expect(revokeUrl).toHaveBeenCalledWith("blob:test");
  });
});
