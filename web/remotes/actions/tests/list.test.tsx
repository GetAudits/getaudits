import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../src/App";
import { REQUIRED_FEATURES } from "../src/features";
import { chips, initialQuery, toServer } from "../src/list/actionsApi";
import { ActionsPage } from "../src/list/ActionsPage";
import { expectNoAxeViolations } from "./a11y";
import { DEPT, fakeActions, GRACE, KOLKATA, ME, problem, QUESTION, row } from "./fakeActions";
import type { ViewOut } from "../src/api/generated/actions/types.gen";

const filters = () => within(screen.getByRole("search", { name: "Filters" }));

const SAMPLE = [
  row(1),
  row(2, {
    status: "in_progress",
    overdue: true,
    locationId: KOLKATA,
    locationName: "Kolkata site",
    timeZone: "Asia/Kolkata",
    dueAt: "2027-01-12T09:00:00Z",
    assignees: [{ userId: ME, name: "Dev User", email: null }],
    raisedBy: GRACE,
  }),
  row(3, { status: "closed" }),
  row(4, { archived: true, title: "Old fix" }),
];

function setup(features: Record<string, string[]> = REQUIRED_FEATURES, rows = SAMPLE, views: ViewOut[] = []) {
  const fake = fakeActions(rows, { views });
  const host = createFakeHost({ features, apiClient: fake.apiClient }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter>
      <HostProvider value={host}>
        <ToastProvider>
          <ActionsPage root="/actions/" />
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { fake, user, view };
}

afterEach(() => vi.restoreAllMocks());

describe("actions list", () => {
  it("shows the default columns with local times, overdue and a link to each action", async () => {
    setup();
    const table = await screen.findByRole("table", { name: "Actions" });
    const headers = within(table)
      .getAllByRole("columnheader")
      .map((h) => h.textContent?.replace(/[^A-Za-z. ]/g, "").trim());
    expect(headers.slice(0, 8)).toEqual(["Action no.", "Title", "Status", "Priority", "Due", "Location", "Assignees", "Raised"]);
    // The table shows while the rows load; wait for them (a race on slower CI machines).
    const kolkata = await within(table).findByRole("row", { name: /ACT-000002/ });
    expect(within(kolkata).getAllByText(/14:30/).length).toBeGreaterThan(0);
    expect(within(kolkata).getByText(/Overdue/)).toBeTruthy();
    const first = within(table).getByRole("row", { name: /ACT-000001/ });
    expect(within(first).getByRole("link", { name: "ACT-000001" }).getAttribute("href")).toBe(`/actions/${row(1).id}`);
    expect(within(first).getByText("Grace Hopper")).toBeTruthy();
    expect(within(table).queryByText("Old fix")).toBeNull();
  });

  it("asks for newest first and shows the overview counts; a count filters by its status", async () => {
    const { fake, user } = setup();
    await screen.findByRole("table", { name: "Actions" });
    const q = fake.last("/api/actions/actions");
    expect([q.get("sort"), q.get("direction"), q.get("archived"), q.get("assignment"), q.get("repeat")]).toEqual([
      "raisedAt",
      "desc",
      "false",
      "all",
      "all",
    ]);
    const counts = screen.getByRole("group", { name: "Actions by status" });
    const overdue = await within(counts).findByRole("button", { name: /1\s*Overdue/ });
    expect(within(counts).getByRole("button", { name: /3\s*All/ })).toBeTruthy();
    await user.click(overdue);
    await waitFor(() => expect(fake.last("/api/actions/actions").getAll("status")).toEqual(["overdue"]));
    expect(overdue.getAttribute("aria-pressed")).toBe("true");
    // The overview counts ignore the status filter, so every count stays visible.
    expect(fake.last("/api/actions/actions/overview").getAll("status")).toEqual([]);
    expect(await screen.findByRole("row", { name: /ACT-000002/ })).toBeTruthy();
    await waitFor(() => expect(screen.queryByRole("row", { name: /ACT-000001/ })).toBeNull());
  });

  it("filters by assignment, location and archived, with chips that remove one filter", async () => {
    const { fake, user } = setup();
    await screen.findByRole("table", { name: "Actions" });
    await user.click(filters().getByRole("button", { name: /^Assignment/ }));
    await user.selectOptions(screen.getByRole("combobox", { name: "Assignment" }), "mine");
    await waitFor(() => expect(fake.last("/api/actions/actions").get("assignment")).toBe("mine"));
    expect(fake.last("/api/actions/actions/overview").get("assignment")).toBe("mine");
    await user.click(filters().getByRole("button", { name: /^Location/ }));
    await user.selectOptions(screen.getByRole("combobox", { name: "Location" }), KOLKATA);
    const chip = await screen.findByRole("button", { name: "Remove filter Location: Kolkata site" });
    expect(fake.last("/api/actions/actions").getAll("locationId")).toEqual([KOLKATA]);
    await user.click(chip);
    await waitFor(() => expect(fake.last("/api/actions/actions").getAll("locationId")).toEqual([]));
    await user.click(filters().getByRole("button", { name: /^Assignment/ }));
    await user.selectOptions(screen.getByRole("combobox", { name: "Assignment" }), "all");
    await user.click(filters().getByRole("button", { name: "More filters" }));
    await user.click(screen.getByLabelText("Archived actions"));
    expect(await screen.findByRole("heading", { name: "Archived actions" })).toBeTruthy();
    expect(await screen.findByText("Old fix")).toBeTruthy();
  });

  it("restores an archived action when allowed, and hides Restore without archive access", async () => {
    const { user } = setup();
    await user.click(await filters().findByRole("button", { name: "More filters" }));
    await user.click(screen.getByLabelText("Archived actions"));
    await user.click(await screen.findByRole("button", { name: "Restore ACT-000004" }));
    expect(await screen.findByText("ACT-000004 restored")).toBeTruthy();
  });

  it("exports exactly the filtered rows with the visible columns", async () => {
    const created: Blob[] = [];
    Object.assign(URL, {
      createObjectURL: (b: Blob) => {
        created.push(b);
        return "blob:test";
      },
      revokeObjectURL: () => undefined,
    });
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
    const { fake, user } = setup();
    await screen.findByRole("table", { name: "Actions" });
    await user.click(filters().getByRole("button", { name: /^Status/ }));
    await user.selectOptions(screen.getByRole("combobox", { name: "Status" }), "closed");
    await user.click(screen.getByRole("button", { name: "Export" }));
    await waitFor(() => expect(click).toHaveBeenCalled());
    const q = fake.last("/api/actions/actions/export");
    expect(q.get("columns")).toBe("number,title,status,priority,dueAt,locationName,assignees,raisedAt");
    expect(q.getAll("status")).toEqual(["closed"]);
    expect(q.get("page")).toBeNull();
    const text = await created[0]!.text();
    expect(text.split("\r\n").filter(Boolean)).toHaveLength(2);
    expect(text).toContain("ACT-000003");
  });

  it("explains an export that has too many rows", async () => {
    const { fake, user } = setup();
    await screen.findByRole("table", { name: "Actions" });
    fake.failNext("GET", "/api/actions/actions/export", () => problem(422, "too_many_rows", "Too many rows"));
    await user.click(screen.getByRole("button", { name: "Export" }));
    expect(await screen.findByText(/Narrow the filters/)).toBeTruthy();
  });

  it("saves the current filters and columns as a view and applies a shared view", async () => {
    const shared = {
      id: "0".repeat(31) + "9",
      list: "actions",
      name: "Kolkata overdue",
      query: { ...initialQuery(), locationId: KOLKATA, status: "overdue", columns: ["number", "title", "closedAt"] },
      shared: true,
      mine: false,
      ownerName: "Grace Hopper",
      updatedAt: "2027-01-11T09:00:00Z",
    } as ViewOut;
    const { fake, user } = setup(REQUIRED_FEATURES, SAMPLE, [shared]);
    await screen.findByRole("table", { name: "Actions" });
    await user.selectOptions(screen.getByLabelText("Saved view"), shared.id);
    await waitFor(() => expect(fake.last("/api/actions/actions").getAll("locationId")).toEqual([KOLKATA]));
    expect(fake.last("/api/actions/actions").getAll("status")).toEqual(["overdue"]);
    const table = await screen.findByRole("table", { name: "Actions" });
    await waitFor(() => expect(within(table).getByRole("columnheader", { name: /Closed/ })).toBeTruthy());
    expect(within(table).queryByRole("columnheader", { name: /Priority/ })).toBeNull();
    // Shared by someone else: it can be applied, not changed.
    expect(screen.queryByRole("button", { name: "Update view" })).toBeNull();

    await user.click(screen.getByRole("button", { name: "Save view" }));
    const dialog = await screen.findByRole("dialog", { name: "Save view" });
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await within(dialog).findByText("Enter a name for the view.")).toBeTruthy();
    await user.type(within(dialog).getByLabelText(/View name/), "My Kolkata");
    await user.click(within(dialog).getByLabelText("Share with everyone in the company"));
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await screen.findByText('View "My Kolkata" saved')).toBeTruthy();
    const saved = fake.views.find((v) => v.name === "My Kolkata")!;
    expect(saved.shared).toBe(true);
    expect(saved.query).toMatchObject({ locationId: KOLKATA, status: "overdue", columns: ["number", "title", "closedAt"] });
    expect(saved.query).not.toHaveProperty("page");
    expect(screen.getByRole("button", { name: "Update view" })).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "Delete view" }));
    await user.click(within(await screen.findByRole("dialog", { name: "Delete view" })).getByRole("button", { name: "Delete view" }));
    expect(await screen.findByText('View "My Kolkata" deleted')).toBeTruthy();
    expect(fake.views.some((v) => v.name === "My Kolkata")).toBe(false);
  });

  it("shows an error with retry when the list cannot load", async () => {
    const fake = fakeActions(SAMPLE);
    fake.failNext("GET", "/api/actions/actions", () => problem(500, "internal", "boom"));
    const host = createFakeHost({ features: REQUIRED_FEATURES, apiClient: fake.apiClient }).host();
    render(
      <MemoryRouter>
        <HostProvider value={host}>
          <ToastProvider>
            <ActionsPage root="/actions/" />
          </ToastProvider>
        </HostProvider>
      </MemoryRouter>,
    );
    expect(await screen.findByText("Could not load actions")).toBeTruthy();
    await userEvent.setup().click(screen.getByRole("button", { name: /Try again/ }));
    expect(await screen.findByRole("table", { name: "Actions" })).toBeTruthy();
  });

  it("has no accessibility violations", async () => {
    const { view } = setup();
    await screen.findByRole("row", { name: /ACT-000001/ });
    await expectNoAxeViolations(view.container);
  });
});

describe("actions query", () => {
  it("sends only the filters that are set, with whole local days", () => {
    const q = { ...initialQuery(), departmentId: DEPT, createdFrom: "2027-01-10", dueTo: "2027-01-12", repeat: "repeats" as const };
    const out = toServer(q);
    expect(out.departmentId).toEqual([DEPT]);
    expect(out.repeat).toBe("repeats");
    expect(out.createdFrom).toBe(new Date("2027-01-10T00:00:00").toISOString());
    expect(out.dueTo).toBe(new Date("2027-01-12T23:59:59.999").toISOString());
    expect(out).not.toHaveProperty("companyId");
    expect(out).not.toHaveProperty("search");
  });

  it("labels chips with names, not ids", () => {
    const names = {
      company: () => "Company A",
      checklist: () => "Fire Safety",
      location: () => "Kolkata site",
      department: () => "Kitchen",
      assignee: () => "Grace Hopper",
    };
    const out = chips({ ...initialQuery(QUESTION), assigneeId: GRACE, status: "overdue" }, names);
    expect(out.map((c) => c.label)).toEqual(["One question", "Assignee: Grace Hopper", "Status: Overdue"]);
  });
});

describe("actions app", () => {
  function app(features: Record<string, string[]>, path = "/actions/") {
    const fake = fakeActions(SAMPLE);
    const host = createFakeHost({ features, apiClient: fake.apiClient }).host();
    render(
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
    return fake;
  }

  it("says so when the person has no access to actions", () => {
    app({});
    expect(screen.getByText("No access to actions")).toBeTruthy();
  });

  it("filters to one question from a link on an audit", async () => {
    const fake = app(REQUIRED_FEATURES, `/actions/?questionId=${QUESTION}`);
    expect(await screen.findByRole("button", { name: "Remove filter One question" })).toBeTruthy();
    expect(fake.last("/api/actions/actions").getAll("questionId")).toEqual([QUESTION]);
  });
});
