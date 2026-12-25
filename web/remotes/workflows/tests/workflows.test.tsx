import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import App from "../src/App";
import { problemsOf, newDraft, bodyOf, describeConditions } from "../src/workflows/model";
import { locationsWithin } from "../src/workflows/WorkflowEditor";
import { expectNoAxeViolations } from "./a11y";
import { hex, ME, workflow } from "./fakeWorkflows";
import { setup } from "./render";

describe("locations within the chosen companies", () => {
  it("drops a chosen location whose company is no longer chosen, and keeps unknown ones", () => {
    const picks = {
      companies: [],
      locations: [
        { id: "l1", name: "A", code: "A", companyId: "c1", companyName: "C1" },
        { id: "l2", name: "B", code: "B", companyId: "c2", companyName: "C2" },
      ],
      users: [],
      roles: [],
      departments: [],
      checklists: null,
    };
    expect(locationsWithin(["l1", "l2", "gone"], ["c2"], picks)).toEqual(["l2", "gone"]);
    expect(locationsWithin(["l1", "l2"], [], picks)).toEqual(["l1", "l2"]);
  });
});

describe("workflow model", () => {
  it("needs a name, approvers and whole due hours on every level", () => {
    const d = newDraft("audit");
    d.levels[0]!.dueHours = "1.5";
    d.scoreBelow = "101";
    expect(problemsOf(d)).toEqual({
      name: "Enter a name.",
      scoreBelow: "Enter a score above 0 and up to 100, with at most two decimals.",
      "level-1": "Level 1: choose at least one approver.",
      "due-1": "Level 1: enter whole hours from 1 to 720.",
    });
  });

  it("sends only the conditions of the workflow's kind", () => {
    const d = { ...newDraft("action"), name: " Big ones ", scoreBelow: "50", anyFailed: true, priorities: ["High"] };
    d.levels[0]!.userIds = [ME];
    const body = bodyOf(d, 3);
    expect(body).toMatchObject({ name: "Big ones", kind: "action", scoreBelow: null, anyFailed: false, priorities: ["High"], version: 3 });
    expect(body.levels).toEqual([{ approverUserIds: [ME], approverRoleIds: [], submitterManager: false, mode: "one", dueHours: 24, requireSignature: false }]);
  });

  it("describes conditions in words", () => {
    expect(describeConditions(workflow(1, { anyFailed: true }) as never)).toBe("Score below 80; Any failed answer");
    expect(describeConditions(workflow(2, { kind: "action", scoreBelow: null, priorities: ["High", "Urgent"] }) as never)).toBe("Priority High or Urgent");
    expect(describeConditions(workflow(3, { scoreBelow: null }) as never)).toBe("Every submission");
  });
});

describe("workflows list (FR-009-01)", () => {
  it("lists audit workflows with their scope and conditions, and switches to action workflows", async () => {
    const { user, fake, view } = setup(<App />, {
      workflows: [workflow(1, { locationIds: [hex(2)], pendingCount: 2 }), workflow(2, { kind: "action", scoreBelow: null, priorities: ["High"] })],
    });
    const table = await screen.findByRole("table", { name: "Audit workflows" });
    const row = await within(table).findByRole("row", { name: /Workflow 1/ });
    expect(row.textContent).toContain("Locations: Site One");
    expect(row.textContent).toContain("Score below 80");
    expect(row.textContent).toContain("2");
    await expectNoAxeViolations(view.container);
    await user.click(screen.getByRole("button", { name: "Actions" }));
    expect((await screen.findByRole("table", { name: "Action workflows" })).textContent).toContain("Priority High");
    expect(fake.calls.some((c) => c.path === "/api/workflows/workflows" && c.query.get("kind") === "action")).toBe(true);
  });

  it("archives after asking, then the workflow leaves the active list", async () => {
    const { user } = setup(<App />);
    await user.click(await screen.findByRole("button", { name: "Actions for Workflow 1" }));
    await user.click(await screen.findByRole("button", { name: "Archive Workflow 1" }));
    const dialog = await screen.findByRole("dialog", { name: "Archive Workflow 1?" });
    expect(dialog.textContent).toContain("Approvals already pending carry on");
    await user.click(within(dialog).getByRole("button", { name: "Archive" }));
    expect(await screen.findByText("Workflow 1 archived")).toBeTruthy();
    expect(await screen.findByText("No audit workflows yet")).toBeTruthy();
  });

  it("switches to the archived workflows, which cannot be changed", async () => {
    const { user } = setup(<App />, { workflows: [workflow(1), workflow(2, { status: "archived" })] });
    await screen.findByRole("link", { name: "Workflow 1" });
    await user.click(screen.getByRole("button", { name: "Archived" }));
    expect(await screen.findByRole("button", { name: "Restore Workflow 2" })).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Workflow 2" })).toBeNull();
  });

  it("restores from Archived workflows", async () => {
    const { user, fake } = setup(<App />, { path: "/workflows/archived", workflows: [workflow(1, { status: "archived" })] });
    await user.click(await screen.findByRole("button", { name: "Restore Workflow 1" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Restore" }));
    await waitFor(() => expect(fake.workflows[0]!.status).toBe("active"));
  });

  it("hides set up from someone who only decides approvals", async () => {
    setup(<App />, { features: { "feat:approvals": ["approval:portal:view", "approval:portal:edit"] } });
    expect(await screen.findByRole("heading", { name: "Pending approvals" })).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Approval workflows" })).toBeNull();
  });
});

describe("workflow editor (FR-009-02)", () => {
  it("adds an audit workflow with two levels", async () => {
    const { user, fake, view } = setup(<App />, { path: "/workflows/new?kind=audit" });
    await screen.findByRole("heading", { name: "Add audit workflow" });
    await expectNoAxeViolations(view.container);
    await user.click(screen.getByRole("button", { name: "Save workflow" }));
    expect(await screen.findAllByText("Enter a name.")).not.toHaveLength(0);
    expect(screen.getAllByText("Level 1: choose at least one approver.")).not.toHaveLength(0);

    await user.type(screen.getByLabelText(/^Name/), "Low scores");
    await user.click(within(screen.getByRole("group", { name: /^Locations/ })).getByLabelText(/Site One/));
    await user.type(screen.getByLabelText(/^Score below/), "80");
    await user.click(within(screen.getByRole("group", { name: /Level 1 approvers: people/ })).getByLabelText(/Ada Lovelace/));
    await user.click(screen.getByRole("button", { name: "Add level" }));
    const second = screen.getByRole("group", { name: /^Level 2$/ });
    await user.click(within(second).getByLabelText("The submitter's manager"));
    await user.click(within(second).getByLabelText("Approvers must sign"));
    await user.click(screen.getByRole("button", { name: "Save workflow" }));

    expect(await screen.findByText("Low scores added")).toBeTruthy();
    const body = fake.calls.find((c) => c.method === "POST" && c.path === "/api/workflows/workflows")!.body;
    expect(body).toMatchObject({ name: "Low scores", kind: "audit", locationIds: [hex(2)], scoreBelow: 80 });
    expect(body.levels).toEqual([
      { approverUserIds: [ME], approverRoleIds: [], submitterManager: false, mode: "one", dueHours: 24, requireSignature: false },
      { approverUserIds: [], approverRoleIds: [], submitterManager: true, mode: "one", dueHours: 24, requireSignature: true },
    ]);
  });

  it("shows action conditions for an action workflow", async () => {
    setup(<App />, { path: "/workflows/new?kind=action" });
    await screen.findByRole("heading", { name: "Add action workflow" });
    expect(screen.getByLabelText(/Priority is one of/)).toBeTruthy();
    expect(screen.queryByLabelText(/Score below/)).toBeNull();
  });

  it("explains a version conflict when someone saved first", async () => {
    const w = workflow(1);
    const { user, fake } = setup(<App />, { path: `/workflows/${w.id}/edit`, workflows: [w] });
    await screen.findByRole("heading", { name: "Change Workflow 1" });
    fake.workflows[0] = { ...fake.workflows[0]!, version: 2 };
    await user.click(screen.getByRole("button", { name: "Save workflow" }));
    expect(await screen.findAllByText(/Someone saved this workflow after you opened it/)).not.toHaveLength(0);
  });

  it("keeps checklists as they are when the person cannot read checklists", async () => {
    const w = workflow(1, { checklistIds: [hex(8)] });
    setup(<App />, { path: `/workflows/${w.id}/edit`, workflows: [w], checklistsForbidden: true });
    expect(await screen.findByText(/You cannot read checklists, so this workflow keeps the checklists it has \(1\)/)).toBeTruthy();
  });

  it("refuses to change an archived workflow", async () => {
    const w = workflow(1, { status: "archived" });
    setup(<App />, { path: `/workflows/${w.id}/edit`, workflows: [w] });
    expect(await screen.findByText("This workflow is archived")).toBeTruthy();
  });
});
