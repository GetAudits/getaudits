import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import TreeChart, { openBranch } from "../src/hierarchy/TreeChart";
import type { TreeNode } from "../src/hierarchy/TreeView";

/** 2,000 places: 20 regions of 99 sites under one root. */
const big: TreeNode[] = [
  { id: "root", label: "Root", children: Array.from({ length: 20 }, (_, r) => ({ id: `r${r}`, label: `Region ${r}`, children: Array.from({ length: 99 }, (_, s) => ({ id: `r${r}s${s}`, label: `Site ${r}.${s}` })) })) },
];

function Chart() {
  const [open, setOpen] = useState<string | null>(null);
  return <TreeChart label="Places" nodes={big} selectedId={open} onSelect={setOpen} />;
}

describe("the hierarchy as a chart (FR-028-09)", () => {
  it("keeps the details of a chosen place that a search left out", () => {
    render(<TreeChart label="Places" nodes={[{ id: "a", label: "A" }]} selectedId="gone" onSelect={() => {}} details={<p>About Gone</p>} />);
    expect(screen.getByText("About Gone")).toBeTruthy();
    expect(screen.queryByRole("button", { pressed: true })).toBeNull();
  });

  it("opens the single root by itself and draws one branch", () => {
    const map = openBranch(big, null);
    expect(map.columns.map((c) => c.title)).toEqual(["Top level", "Under Root"]);
    expect(openBranch(big, "r3").columns[2]!.nodes).toHaveLength(99);
    expect(openBranch(big, "r3s4").columns).toHaveLength(3);
  });

  it("opens a branch of 2,000 places within a second (AC-028-06)", async () => {
    const start = performance.now();
    render(<Chart />);
    await userEvent.click(screen.getByRole("button", { name: /^Region 3/ }));
    expect(performance.now() - start).toBeLessThan(1000);
    expect(screen.getByRole("button", { name: "Site 3.0" })).toBeTruthy();
    expect(screen.getAllByRole("button", { name: /^(Root|Region|Site)/ }).length).toBeLessThanOrEqual(60);
  });
});
