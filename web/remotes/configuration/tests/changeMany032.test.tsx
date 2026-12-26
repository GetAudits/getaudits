import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider, type ApiClient } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import type { ReactElement } from "react";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { PastChangesPage } from "../src/bulk/PastChangesPage";
import { ACTIONS } from "../src/features";
import { LocationsPage } from "../src/locations/LocationsPage";
import { UsersPage } from "../src/users/UsersPage";
import { makeLocation, makeNode } from "./fakePlatform";
import { makeUser } from "./fakeUsers";

// 032 T3 and T4 (FR-032-01 to 03, 06 to 08): choose, check, change, undo, look back.

type Call = { method: string; path: string; body: Record<string, unknown> };
const change = (extra = {}) => ({
  id: "c1",
  kind: "location",
  createdAt: "2026-12-26T08:00:00Z",
  createdByName: "Ann Field",
  appliedAt: null,
  undoneAt: null,
  undoneByName: null,
  counts: { ready: 2, refused: 1 },
  summary: "Tags",
  canUndo: false,
  ...extra,
});
const SAVED = { appliedAt: "2026-12-26T08:01:00Z", counts: { changed: 2, refused: 1 }, canUndo: true };
const UNDONE = { ...SAVED, undoneAt: "2026-12-26T09:00:00Z", undoneByName: "Ann Field", counts: { undone: 2, refused: 1 }, canUndo: false };

function show(page: ReactElement, { total = 3, fail }: { total?: number; fail?: string } = {}) {
  const calls: Call[] = [];
  let state = change();
  const paged = (items: unknown[], n = items.length) => ({ items, total: n, totalPages: Math.ceil(n / 20), page: 1, size: 20 });
  const answer = (path: string, method: string, asked: URLSearchParams): [number, unknown] => {
    if (path.endsWith("/check")) {
      if (fail) return [422, { error: { code: "too_many", message: fail, details: null, requestId: "t" } }];
      state = change();
      return [201, state];
    }
    if (path.endsWith("/apply")) return [200, (state = change(SAVED))];
    if (path.endsWith("/undo")) return [200, (state = change(UNDONE))];
    if (path.endsWith("/items")) {
      const now = state.undoneAt ? "undone" : state.appliedAt ? "changed" : "ready";
      const items = [
        { id: "l1", name: "Alfama", state: now, reason: null, fields: [{ field: "tags", before: "", after: "Coast" }] },
        { id: "l2", name: "Bandra", state: "refused", reason: "Archived", fields: [] },
      ];
      const only = asked.get("state");
      return [200, paged(only ? items.filter((i) => i.state === only) : items)];
    }
    if (path === "/api/platform/bulk") return [200, paged([change(SAVED)])];
    if (path === "/api/platform/tag-labels") return [200, ["Coast", "City"]];
    if (path === "/api/platform/hierarchy-nodes") return [200, [makeNode(1, { name: "North" })]];
    if (path === "/api/platform/locations") return [200, paged([1, 2, 3].map((n) => makeLocation(n)), total)];
    if (path === "/api/platform/users") return [200, paged([1, 2].map((n) => makeUser(n)), total)];
    if (path === "/api/platform/licence-seats") return [200, { tiers: [], noAccessCount: 0 }];
    if (path === "/api/platform/roles") return [200, paged([{ id: "r1", name: "Auditor", licenceType: "FULL" }])];
    if (path === "/api/platform/users/people-tree") return [200, { items: [{ id: "p1", name: "Lena Vogt" }] }];
    return [404, { error: { code: "not_found", message: `${method} ${path}`, details: null, requestId: "t" } }];
  };
  const apiClient: ApiClient = {
    async fetch(url, init = {}) {
      const path = url.split("?")[0]!;
      const method = (init.method ?? "GET").toUpperCase();
      calls.push({ method, path, body: init.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : {} });
      const [status, body] = answer(path, method, new URLSearchParams(url.split("?")[1]));
      return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
    },
  };
  const host = createFakeHost({
    features: { "feat:locations": Object.values(ACTIONS.location), "feat:users": Object.values(ACTIONS.user), "feat:roles": Object.values(ACTIONS.role) },
    apiClient,
  }).host();
  const view = render(
    <MemoryRouter>
      <HostProvider value={host}>
        <ToastProvider>{page}</ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  const sent = (end: string) => calls.filter((c) => c.method === "POST" && c.path.endsWith(end)).map((c) => c.body);
  return { user: userEvent.setup(), sent, ...view };
}

describe("choosing records (FR-032-01, 06)", () => {
  it("ticks one, the page, then everything that matches, and lets go of it when one is unticked", async () => {
    const { user, container } = show(<LocationsPage />, { total: 45 });
    await user.click(await screen.findByRole("checkbox", { name: "Choose Location 01" }));
    expect(screen.getByText("1 location chosen")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Choose all/ })).toBeNull();
    await user.click(screen.getByRole("checkbox", { name: "Choose this page" }));
    expect(screen.getByText("3 locations chosen")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Choose all 45 that match" }));
    expect(screen.getByText("45 locations chosen")).toBeTruthy();
    expect(await axe(container)).toHaveNoViolations();
    await user.click(screen.getByRole("checkbox", { name: "Choose Location 02" }));
    expect(screen.getByText("2 locations chosen")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Clear choice" }));
    expect(screen.queryByText(/chosen/)).toBeNull();
  });

  it("does not offer more than 500 at once", async () => {
    const { user } = show(<LocationsPage />, { total: 900 });
    await user.click(await screen.findByRole("checkbox", { name: "Choose this page" }));
    expect(screen.queryByRole("button", { name: /Choose all/ })).toBeNull();
    expect(screen.getByText(/up to 500/)).toBeTruthy();
  });
});

describe("changing them (FR-032-02, 03, 05, 07)", () => {
  async function chosen(options = {}) {
    const view = show(<LocationsPage />, options);
    await view.user.click(await screen.findByRole("checkbox", { name: "Choose this page" }));
    await view.user.click(screen.getByRole("button", { name: "Change" }));
    const dialog = await screen.findByRole("dialog", { name: "Change 3 locations" });
    await within(dialog).findByRole("option", { name: "North (Region)" });
    return { ...view, dialog };
  }

  it("asks for something to change, checks, saves only on the last button, then puts it back", async () => {
    const { user, dialog, sent } = await chosen();
    await user.click(within(dialog).getByRole("button", { name: "Check the change" }));
    expect(within(dialog).getByText("Choose at least one thing to change.")).toBeTruthy();
    expect(sent("/check")).toHaveLength(0);

    await user.selectOptions(within(dialog).getByLabelText(/Place in the hierarchy/), "Take out of the hierarchy");
    await user.selectOptions(within(dialog).getByLabelText(/Time zone/), "UTC");
    await user.click(within(dialog).getByRole("button", { name: "Check the change" }));
    const save = await within(dialog).findByRole("button", { name: "Change 2 locations" });
    expect(sent("/check")).toEqual([
      { ids: [1, 2, 3].map((n) => makeLocation(n).id), change: { hierarchyNodeId: null, timeZone: "UTC" } },
    ]);
    expect(within(dialog).getByText(/Nothing is saved yet/)).toBeTruthy();
    expect(await within(dialog).findByText("Archived")).toBeTruthy();
    expect(sent("/apply")).toHaveLength(0);
    expect(await axe(dialog)).toHaveNoViolations();

    await user.click(save);
    expect(await within(dialog).findByText(/2 locations changed/)).toBeTruthy();
    expect(sent("/apply")).toHaveLength(1);
    await user.click(within(dialog).getByRole("button", { name: "Undo" }));
    expect(await within(dialog).findByText("2 locations put back.")).toBeTruthy();
    expect(within(dialog).queryByRole("button", { name: "Undo" })).toBeNull();
  });

  it("shows every record again after saving, whatever result was chosen before", async () => {
    const { user, dialog } = await chosen();
    await user.selectOptions(within(dialog).getByLabelText(/Time zone/), "UTC");
    await user.click(within(dialog).getByRole("button", { name: "Check the change" }));
    await within(dialog).findByText("Bandra");
    await user.click(within(dialog).getByRole("button", { name: "Will change" }));
    await waitFor(() => expect(within(dialog).queryByText("Bandra")).toBeNull());

    await user.click(within(dialog).getByRole("button", { name: "Change 2 locations" }));
    await within(dialog).findByText(/2 locations changed/);
    expect(await within(dialog).findByText("Bandra")).toBeTruthy();
    expect(within(dialog).getByText("Alfama")).toBeTruthy();
  });

  it("keeps what was filled in when going back, and says why a check was refused", async () => {
    const { user, dialog } = await chosen();
    await user.selectOptions(within(dialog).getByLabelText(/Time zone/), "UTC");
    await user.click(within(dialog).getByRole("button", { name: "Check the change" }));
    await user.click(await within(dialog).findByRole("button", { name: "Back" }));
    expect(within(dialog).getByLabelText<HTMLSelectElement>(/Time zone/).value).toBe("UTC");
  });

  it("shows the server's reason", async () => {
    const { user, dialog } = await chosen({ fail: "This covers 612 records" });
    await user.selectOptions(within(dialog).getByLabelText(/Time zone/), "UTC");
    await user.click(within(dialog).getByRole("button", { name: "Check the change" }));
    expect(await within(dialog).findByText("This covers 612 records")).toBeTruthy();
  });

  it("changes people: role, who they report to and where they are responsible", async () => {
    const { user, sent } = show(<UsersPage />);
    await user.click(await screen.findByRole("checkbox", { name: "Choose Person 01" }));
    await user.click(screen.getByRole("button", { name: "Change" }));
    const dialog = await screen.findByRole("dialog", { name: "Change 1 person" });
    await within(dialog).findByRole("option", { name: "Auditor (Full licence)" });
    await user.selectOptions(within(dialog).getByLabelText(/Role/), "r1");
    await user.selectOptions(await within(dialog).findByLabelText(/Reports to/), "Lena Vogt");
    await user.type(within(dialog).getByRole("searchbox", { name: "Find locations: make responsible for" }), "Loc{Enter}");
    await user.click(await within(dialog).findByRole("checkbox", { name: "Location 02" }));
    await user.click(within(dialog).getByRole("button", { name: "Check the change" }));
    await waitFor(() =>
      expect(sent("/users/check")).toEqual([
        { ids: [makeUser(1).id], change: { roleId: "r1", reportsToUserId: "p1", addLocations: [makeLocation(2).id] } },
      ]),
    );
  });

  it("changes only the people the filters show when everyone that matches is chosen", async () => {
    const { user, sent } = show(<UsersPage />, { total: 45 });
    await screen.findByRole("checkbox", { name: "Choose Person 01" });
    await user.selectOptions(await screen.findByLabelText("Role", { selector: "select" }), "r1");
    await user.click(await screen.findByRole("checkbox", { name: "Choose this page" }));
    await user.click(screen.getByRole("button", { name: "Choose all 45 that match" }));
    await user.click(screen.getByRole("button", { name: "Change" }));
    const dialog = await screen.findByRole("dialog", { name: "Change 45 people" });
    await user.selectOptions(await within(dialog).findByLabelText(/Reports to/), "Lena Vogt");
    await user.click(within(dialog).getByRole("button", { name: "Check the change" }));
    await waitFor(() => expect(sent("/users/check")).toEqual([{ match: { roleId: "r1" }, change: { reportsToUserId: "p1" } }]));
  });
});

describe("Past changes (FR-032-07, 08)", () => {
  it("lists them, opens the records and undoes one after asking", async () => {
    const { user, sent, container } = show(<PastChangesPage />);
    await user.click(await screen.findByRole("button", { name: "Actions for Tags" }));
    expect(await axe(container)).toHaveNoViolations();
    await user.click(screen.getByRole("button", { name: /See records/ }));
    const records = await screen.findByRole("dialog", { name: "Tags" });
    expect(await within(records).findByText("Alfama")).toBeTruthy();
    await user.click(within(records).getByRole("button", { name: "Done" }));
    await user.click(screen.getByRole("button", { name: "Actions for Tags" }));
    await user.click(screen.getByRole("button", { name: /^Undo/ }));
    expect(sent("/undo")).toHaveLength(0);
    await user.click(within(screen.getByRole("dialog", { name: "Undo this change?" })).getByRole("button", { name: "Undo the change" }));
    expect(await screen.findByText("2 locations put back.")).toBeTruthy();
    expect(sent("/undo")).toHaveLength(1);
  });
});
