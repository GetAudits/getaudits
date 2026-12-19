import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it } from "vitest";
import App from "../src/App";
import { REQUIRED_FEATURES } from "../src/features";
import { mineToServer } from "../src/mine/myActionsApi";
import { expectNoAxeViolations } from "./a11y";
// Compile the lazy screens when the file loads, not inside a test's wait (cold parallel runs).
import "../src/mine/MyActionsPage";
import "../src/extensions/ExtensionsPage";
import { fakeActions, GRACE, hex, ME, row } from "./fakeActions";

const mine = [{ userId: ME, email: null, name: "Dev User" }];
const ROWS = [
  row(1, { assignees: mine, status: "open", title: "Fix the gate" }),
  row(2, { assignees: mine, status: "submitted", title: "Mop the floor" }),
  row(3, { assignees: mine, status: "closed", title: "Paint the wall", closedAt: "2027-01-05T10:00:00Z" }),
  row(4, { assignees: [{ userId: GRACE, email: null, name: "Grace Hopper" }], status: "open", title: "Someone else's" }),
];

function pending(n: number, over: Record<string, unknown> = {}) {
  return {
    id: hex(8600 + n),
    actionId: hex(1000 + n),
    actionNumber: `ACT-00000${n}`,
    actionTitle: `Fix item ${n}`,
    locationName: "London site",
    timeZone: "Europe/London",
    dueAt: "2027-01-12T09:00:00Z",
    requestedDueAt: "2027-01-20T09:00:00Z",
    reason: n === 1 ? "Parts on order" : "Contractor on leave",
    status: "pending",
    requestedBy: GRACE,
    requestedByEmail: null,
    requestedByName: "Grace Hopper",
    decidedBy: null,
    decidedByName: null,
    decidedAt: null,
    decisionNote: null,
    createdAt: "2027-01-11T10:00:00Z",
    canDecide: true,
    ...over,
  };
}

function renderAt(path: string, extensions: Record<string, unknown>[] = []) {
  const fake = fakeActions(ROWS, { extensions });
  const host = createFakeHost({ features: REQUIRED_FEATURES, apiClient: fake.apiClient }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter initialEntries={[path]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Routes>
            <Route path="/actions/*" element={<App />} />
          </Routes>
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { fake, user, view };
}

describe("my actions", () => {
  it("lists only my actions, with To do and Closed tabs", async () => {
    const { fake, user } = renderAt("/actions/mine");
    const table = await screen.findByRole("table", { name: "My actions to do" });
    await waitFor(() => expect(within(table).getByText("Fix the gate")).toBeTruthy());
    expect(within(table).getByText("Mop the floor")).toBeTruthy();
    expect(within(table).queryByText("Paint the wall")).toBeNull();
    expect(within(table).queryByText("Someone else's")).toBeNull();
    expect(fake.last("/api/actions/actions").get("sort")).toBe("dueAt");

    await user.click(screen.getByRole("tab", { name: "Closed" }));
    const closed = await screen.findByRole("table", { name: "My closed actions" });
    await waitFor(() => expect(within(closed).getByText("Paint the wall")).toBeTruthy());
    expect(within(closed).queryByText("Fix the gate")).toBeNull();
    expect(screen.getByRole("tab", { name: "Closed" }).getAttribute("aria-selected")).toBe("true");
  });

  it("searches within the tab and moves between tabs with the arrow keys", async () => {
    const { fake, user } = renderAt("/actions/mine");
    await screen.findByRole("table", { name: "My actions to do" });
    await user.type(screen.getByRole("searchbox", { name: "Search my actions" }), "mop{Enter}");
    await waitFor(() => expect(fake.last("/api/actions/actions").get("search")).toBe("mop"));
    await waitFor(() => expect(screen.queryByText("Fix the gate")).toBeNull());
    screen.getByRole("tab", { name: "To do" }).focus();
    await user.keyboard("{ArrowRight}");
    expect(document.activeElement).toBe(screen.getByRole("tab", { name: "Closed" }));
    await screen.findByRole("table", { name: "My closed actions" });
  });

  it("asks the service for open work soonest first and closed work latest first", () => {
    expect(mineToServer({ tab: "todo", search: "", page: 1, size: 25 })).toMatchObject({
      assignment: "mine",
      status: ["open", "in_progress", "submitted", "rejected"],
      sort: "dueAt",
      direction: "asc",
    });
    expect(mineToServer({ tab: "closed", search: "x", page: 2, size: 10 })).toMatchObject({
      status: ["closed"],
      sort: "closedAt",
      direction: "desc",
      search: "x",
      page: 2,
    });
  });

  it("has no accessibility violations", async () => {
    const { view } = renderAt("/actions/mine");
    await screen.findByText("Fix the gate");
    await expectNoAxeViolations(view.container);
  });
});

describe("extension review", () => {
  it("opens on Pending review with counts, and searches by reason", async () => {
    const { fake, user } = renderAt("/actions/extensions", [
      pending(1),
      pending(2),
      pending(3, { status: "approved", canDecide: false, decidedByName: "Alex Approver" }),
    ]);
    expect(await screen.findByRole("tab", { name: "Pending review (2)" })).toBeTruthy();
    expect(screen.getByRole("tab", { name: "All (3)" })).toBeTruthy();
    const table = screen.getByRole("table", { name: "Extension requests" });
    await waitFor(() => expect(within(table).getByText("ACT-000001")).toBeTruthy());
    expect(within(table).queryByText("ACT-000003")).toBeNull();
    await user.type(screen.getByRole("searchbox", { name: "Search requests" }), "contractor{Enter}");
    await waitFor(() => expect(within(table).queryByText("ACT-000001")).toBeNull());
    expect(within(table).getByText("ACT-000002")).toBeTruthy();
    expect(fake.last("/api/actions/extensions").get("search")).toBe("contractor");
    await user.click(screen.getByRole("tab", { name: /^Approved/ }));
    await waitFor(() => expect(fake.last("/api/actions/extensions").get("tab")).toBe("approved"));
  });

  it("approves a request and refuses one only with a reason", async () => {
    const { fake, user } = renderAt("/actions/extensions", [pending(1), pending(2)]);
    await user.click(await screen.findByRole("button", { name: "Approve ACT-000001" }));
    const approve = await screen.findByRole("dialog", { name: /Approve the new due date for ACT-000001/ });
    await user.click(within(approve).getByRole("button", { name: "Approve" }));
    expect(await screen.findByText("New due date approved for ACT-000001")).toBeTruthy();
    expect(fake.extensions[0]!.status).toBe("approved");

    await user.click(await screen.findByRole("button", { name: "Refuse ACT-000002" }));
    const refuse = await screen.findByRole("dialog", { name: /Refuse the request for ACT-000002/ });
    await user.click(within(refuse).getByRole("button", { name: "Refuse" }));
    expect(fake.extensions[1]!.status).toBe("pending");
    await user.type(within(refuse).getByLabelText(/Why is it refused/), "Use the spare hinge");
    await user.click(within(refuse).getByRole("button", { name: "Refuse" }));
    expect(await screen.findByText("Request refused for ACT-000002")).toBeTruthy();
    expect(fake.lastBody("POST", `/api/actions/extensions/${hex(8602)}/reject`)).toEqual({ reason: "Use the spare hinge" });
  });

  it("offers no decision where the service says the caller may not decide", async () => {
    renderAt("/actions/extensions", [pending(1, { canDecide: false })]);
    await screen.findByText("ACT-000001");
    expect(screen.queryByRole("button", { name: /Approve ACT/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /Refuse ACT/ })).toBeNull();
  });

  it("shows the service's refusal in the dialog", async () => {
    const { fake, user } = renderAt("/actions/extensions", [pending(1)]);
    fake.failNext("POST", "/api/actions/extensions/", () =>
      new Response(JSON.stringify({ error: { code: "decided", message: "This request was already approved", details: null } }), {
        status: 409,
        headers: { "content-type": "application/json" },
      }),
    );
    await user.click(await screen.findByRole("button", { name: "Approve ACT-000001" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Approve" }));
    expect(await within(dialog).findByText("This request was already approved")).toBeTruthy();
  });

  it("has no accessibility violations", async () => {
    const { view } = renderAt("/actions/extensions", [pending(1)]);
    await screen.findByText("ACT-000001");
    await expectNoAxeViolations(view.container);
  });
});
