import { ConnectionMap } from "@getaudits/ui-parts/connection-map";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { fold, linePath, untangle } from "../../../packages/ui-parts/src/mapModel";
import App from "../src/App";
import { expectNoAxeViolations } from "./a11y";
import { ME } from "./fakeWorkflows";
import { setup } from "./render";

const box = (id: string) => ({ id, title: id.toUpperCase() });
const many = Array.from({ length: 90 }, (_, i) => box(`n${i}`));

describe("map positions (028)", () => {
  it("puts boxes beside what they connect to, so lines do not cross", () => {
    const columns = [
      { id: "a", title: "A", nodes: [box("a1"), box("a2")] },
      { id: "b", title: "B", nodes: [box("lone"), box("b1"), box("b2")] },
    ];
    const out = untangle(columns, [{ from: "a2", to: "b1" }, { from: "a1", to: "b2" }]);
    expect(out[1]!.nodes.map((n) => n.id)).toEqual(["b2", "b1", "lone"]);
  });

  it("keeps short columns whole, folds the long one, and never folds the chosen box", () => {
    const out = fold([{ id: "a", title: "A", nodes: [box("a1")] }, { id: "b", title: "B", nodes: many }], 60, new Set(["n89"]));
    expect(out[0]!.hidden).toBe(0);
    expect(out[1]!.nodes).toHaveLength(59);
    expect(out[1]!.hidden).toBe(31);
    expect(out[1]!.nodes.at(-1)!.id).toBe("n89");
  });

  it("draws from the right side of one box to the left side of the other", () => {
    const d = linePath({ left: 0, right: 100, top: 0, bottom: 40 }, { left: 200, right: 300, top: 60, bottom: 100 });
    expect(d).toMatch(/^M100,20C/);
    expect(d).toContain("198,80");
  });
});

describe("ConnectionMap (028)", () => {
  it("works from the keyboard, opens details, and says the same as a list", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    const view = render(
      <ConnectionMap
        label="Sample"
        columns={[{ id: "a", title: "From", nodes: [box("a1")] }, { id: "b", title: "To", nodes: many }]}
        links={[{ from: "a1", to: "n0" }]}
        selected="a1"
        onSelect={onSelect}
        details={<p>About A1</p>}
        sentences={["A1 goes to N0."]}
      />,
    );
    await expectNoAxeViolations(view.container);
    expect(within(screen.getByRole("region", { name: "Details" })).getByText("About A1")).toBeTruthy();
    await user.tab();
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "A1", pressed: true }));
    await user.tab();
    await user.keyboard("{Enter}");
    expect(onSelect).toHaveBeenCalledWith("n0");
    await user.click(screen.getByRole("button", { name: "and 31 more" }));
    expect((screen.getByText("A1 goes to N0.").closest("details") as HTMLDetailsElement).open).toBe(true);
  });
});

describe("a workflow as a map (FR-028-07)", () => {
  it("changes the same workflow as the form", async () => {
    const { user, fake, view } = setup(<App />, { path: "/workflows/new?kind=audit" });
    await user.type(await screen.findByLabelText(/^Name/), "Low scores");
    await user.click(screen.getByRole("button", { name: "Map" }));
    const map = await screen.findByRole("group", { name: "Steps of this workflow" }, { timeout: 5000 });
    await expectNoAxeViolations(view.container);

    // Saving with a gap opens the box that has it.
    await user.click(within(map).getByRole("button", { name: /^An audit is submitted/ }));
    await user.click(screen.getByRole("button", { name: "Save workflow" }));
    expect(within(map).getByRole("button", { name: /^Nobody yet/, pressed: true }).textContent).toContain("Needs a change");
    await user.click(within(screen.getByRole("group", { name: /Level 1 approvers: people/ })).getByLabelText(/Ada Lovelace/));
    expect(within(map).getByRole("button", { name: /^Ada Lovelace/ })).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "Add level" }));
    await user.click(screen.getByLabelText("The submitter's manager"));
    await user.click(screen.getByRole("button", { name: "Move level 2 up" }));
    // The button pressed is gone with its step, so the step's new box has the focus.
    await waitFor(() => expect(document.activeElement).toBe(within(map).getByRole("button", { name: /^The submitter's manager/, pressed: true })));
    const due = screen.getByLabelText(/^Due within/);
    await user.clear(due);
    await user.click(within(map).getByRole("button", { name: /^Ada Lovelace/ }));
    await user.click(screen.getByRole("button", { name: "Save workflow" }));
    await user.click(within(map).getByRole("button", { name: /^Ada Lovelace/ }));
    await user.click(within(screen.getByRole("alert")).getAllByRole("link")[0]!);
    await waitFor(() => expect(document.activeElement?.id).toBe("level-1-due"));
    await user.type(document.activeElement!, "24");
    await user.click(within(map).getByRole("button", { name: /^An audit is submitted/ }));
    await user.type(screen.getByLabelText(/^Score below/), "80");
    expect(within(map).getByRole("button", { name: /score below 80%/ })).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "Form" }));
    expect((screen.getByLabelText(/^Score below/) as HTMLInputElement).value).toBe("80");
    await user.click(screen.getByRole("button", { name: "Save workflow" }));
    expect(await screen.findByText("Low scores added")).toBeTruthy();
    const body = fake.calls.find((c) => c.method === "POST" && c.path === "/api/workflows/workflows")!.body as { levels: unknown[] };
    expect(body.levels).toMatchObject([{ submitterManager: true }, { approverUserIds: [ME] }]);
  }, 30_000);
});
