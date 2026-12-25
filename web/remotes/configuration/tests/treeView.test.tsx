import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { axe } from "jest-axe";
import { TreeView, type TreeNode } from "../src/hierarchy/TreeView";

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

  it("keeps a tab stop when the chosen node leaves the tree", () => {
    const { container } = render(<TreeView label="Hierarchy" nodes={nodes} selectedId="gone" />);
    expect(container.querySelectorAll('[tabindex="0"]')).toHaveLength(1);
  });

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
    expect(await axe(container)).toHaveNoViolations();
  });

  it("uses one tab stop", () => {
    render(<Harness />);
    const stops = screen.getAllByRole("treeitem").filter((el) => el.tabIndex === 0);
    expect(stops).toHaveLength(1);
  });
});
