import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider, type ApiClient } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import type { ComponentType } from "react";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { AuditTrailPage } from "../src/governance/AuditTrailPage";
import { trailQuery, words } from "../src/governance/governanceApi";
import { GovernancePage } from "../src/governance/GovernancePage";
import { REQUIRED_FEATURES } from "../src/features";
import { problem, type Call } from "./fakeAccess";

// 009 T17 (FR-009-18, 20, 21; AC-009-07, 11): the Governance and Audit trail pages.

const hex = (n: number) => n.toString(16).padStart(32, "0");
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const DEFAULTS = {
  captureAtStart: "off",
  captureAtCompletion: "off",
  stampPhotos: false,
  galleryPhotoDetails: false,
  accuracy: "standard",
  accuracyMeters: 100,
  dateFormat: "D MMM YYYY",
  updatedAt: null,
  updatedBy: null,
};

const ENTRIES = [
  {
    id: hex(1),
    at: "2027-01-06T11:00:00Z",
    userId: hex(0xb),
    userName: "Bea Auditor",
    module: "actions",
    recordType: "action",
    recordId: hex(0xa1),
    reference: "ACT-0007",
    action: "close",
    summary: ["status"],
  },
  {
    id: hex(2),
    at: "2027-01-06T09:00:00Z",
    userId: hex(0xa),
    userName: "Ada Admin",
    module: "forms",
    recordType: "checklist",
    recordId: hex(0xa2),
    reference: "Fire safety",
    action: "publish",
    summary: ["status", "version"],
  },
];

function fakePlatform() {
  const calls: Call[] = [];
  let governance: Record<string, unknown> = { ...DEFAULTS };
  function handle(method: string, url: URL, body: Record<string, unknown>): Response {
    const path = url.pathname;
    if (path === "/api/platform/governance" && method === "GET") return json(200, governance);
    if (path === "/api/platform/governance" && method === "PUT") {
      governance = { ...governance, ...body, accuracyMeters: body.accuracy === "strict" ? 25 : 100, updatedAt: "2027-01-06T12:00:00Z", updatedBy: hex(0xa) };
      return json(200, governance);
    }
    if (path === "/api/platform/governance/reset" && method === "POST") {
      governance = { ...DEFAULTS, updatedAt: "2027-01-06T12:05:00Z", updatedBy: hex(0xa) };
      return json(200, governance);
    }
    if (path === "/api/platform/audit-trail") {
      const userId = url.searchParams.get("userId");
      const items = ENTRIES.filter((e) => !userId || e.userId === userId);
      return json(200, { items, total: items.length, totalPages: 1, page: 1, size: 25 });
    }
    if (path === "/api/platform/audit-trail/facets") {
      return json(200, { modules: ["actions", "forms", "platform"], recordTypes: ["action", "checklist"], actions: ["close", "publish"] });
    }
    if (path === "/api/platform/users") {
      // Two pages: Who must list everyone, not only the first page (CodeAnt on #417).
      const page = Number(url.searchParams.get("page") ?? "1");
      const items = page === 1 ? [{ id: hex(0xb), name: "Bea Auditor" }] : [{ id: hex(0xa), name: "Ada Admin" }];
      return json(200, { items, total: 2, totalPages: 2, page, size: 100 });
    }
    if (path === "/api/platform/audit-trail/csv") {
      return new Response("\ufeffWhen,Who\r\n", { status: 200, headers: { "Content-Type": "text/csv" } });
    }
    return problem(404, "not_found", `No fake route for ${method} ${path}`);
  }
  const apiClient: ApiClient = {
    async fetch(path, init = {}) {
      const url = new URL(path, "http://fake.invalid");
      const method = (init.method ?? "GET").toUpperCase();
      const body = typeof init.body === "string" ? JSON.parse(init.body) : {};
      calls.push({ method, path: url.pathname, query: url.searchParams, body });
      return handle(method, url, body);
    },
  };
  return { apiClient, calls };
}

function setup(Page: ComponentType, features: Record<string, string[]> = REQUIRED_FEATURES) {
  const platform = fakePlatform();
  const host = createFakeHost({ features, apiClient: platform.apiClient }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter>
      <HostProvider value={host}>
        <ToastProvider>
          <Page />
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { platform, user, ...view };
}

describe("Governance page", () => {
  it("shows the defaults, saves changes and resets them (FR-009-18)", async () => {
    const { user, platform, container } = setup(GovernancePage);
    const start = await screen.findByRole("combobox", { name: /Capture location when an audit starts/ });
    expect(screen.getByText("These are the defaults; nothing has been saved yet.")).toBeTruthy();
    expect((screen.getByRole("button", { name: "Save" }) as HTMLButtonElement).disabled).toBe(true);
    await user.selectOptions(start, "required");
    await user.selectOptions(screen.getByRole("combobox", { name: /Location accuracy/ }), "strict");
    await user.click(screen.getByRole("checkbox", { name: /Stamp camera photos/ }));
    await user.selectOptions(screen.getByRole("combobox", { name: /Date format/ }), "DD/MM/YYYY");
    expect(screen.getByText(/for example 06\/01\/2027/)).toBeTruthy();
    expect(await axe(container)).toHaveNoViolations();
    await user.click(screen.getByRole("button", { name: "Save" }));
    await screen.findByText(/Governance settings saved/);
    const put = platform.calls.find((c) => c.method === "PUT")!.body;
    expect(put).toEqual({
      captureAtStart: "required",
      captureAtCompletion: "off",
      stampPhotos: true,
      galleryPhotoDetails: false,
      accuracy: "strict",
      dateFormat: "DD/MM/YYYY",
    });
    expect(screen.getByText(/Last saved/)).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "Reset to defaults" }));
    await user.click(within(await screen.findByRole("dialog", { name: "Reset to defaults" })).getByRole("button", { name: "Reset" }));
    await screen.findByText("Governance settings reset to the defaults.");
    expect((screen.getByRole("combobox", { name: /Capture location when an audit starts/ }) as HTMLSelectElement).value).toBe("off");
  });

  it("is read only without the edit action", async () => {
    setup(GovernancePage, { ...REQUIRED_FEATURES, "feat:governance": ["governance:portal:view"] });
    const start = await screen.findByRole("combobox", { name: /Capture location when an audit starts/ });
    expect(start.matches(":disabled")).toBe(true);
    expect(screen.queryByRole("button", { name: "Save" })).toBeNull();
    expect(screen.getByText(/Only people who can edit governance/)).toBeTruthy();
  });
});

describe("Audit trail page", () => {
  it("lists changes newest first in words, filters by who, and passes the accessibility check (AC-009-07)", async () => {
    const { user, platform, container } = setup(AuditTrailPage);
    const table = await screen.findByRole("table", { name: "Audit trail" });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows[0]!.textContent).toContain("Bea Auditor");
    expect(rows[0]!.textContent).toContain("Action: ACT-0007");
    expect(rows[1]!.textContent).toContain("Checklists");
    expect(rows[1]!.textContent).toContain("Status, Version");
    expect(await axe(container)).toHaveNoViolations();

    await user.click(await screen.findByRole("button", { name: /^Who(:|$)/, expanded: false }));
    const who = screen.getByRole("combobox", { name: "Who" });
    await waitFor(() => expect(within(who).getByRole("option", { name: "Ada Admin" })).toBeTruthy());
    await user.selectOptions(who, hex(0xa));
    await waitFor(() => expect(within(table).getAllByRole("row")).toHaveLength(2));
    expect(platform.calls.at(-1)!.query.get("userId")).toBe(hex(0xa));
    await user.click(screen.getByRole("button", { name: /Clear filters/ }));
    await waitFor(() => expect(within(table).getAllByRole("row")).toHaveLength(3));
  });

  it("says when the end date is before the start date and does not ask the server", async () => {
    const { user, platform } = setup(AuditTrailPage);
    await screen.findByRole("table", { name: "Audit trail" });
    const before = platform.calls.filter((c) => c.path === "/api/platform/audit-trail").length;
    await user.click(screen.getByRole("button", { name: "More filters" }));
    await user.type(screen.getByLabelText("From"), "2027-01-07");
    await user.type(screen.getByLabelText("To"), "2027-01-06");
    expect(await screen.findByText("The end date is before the start date.")).toBeTruthy();
    await new Promise((r) => setTimeout(r, 400));
    const after = platform.calls.filter((c) => c.path === "/api/platform/audit-trail" && c.query.get("to"));
    expect(after.length).toBe(0);
    expect(platform.calls.filter((c) => c.path === "/api/platform/audit-trail").length).toBeGreaterThanOrEqual(before);
    expect((screen.getByRole("button", { name: "Export CSV" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("exports the filters on screen, even before they apply (CodeAnt on #417)", async () => {
    // jsdom has no object URLs: stand them in for this test.
    const created = vi.fn(() => "blob:trail");
    Object.defineProperty(URL, "createObjectURL", { value: created, configurable: true });
    Object.defineProperty(URL, "revokeObjectURL", { value: vi.fn(), configurable: true });
    const { user, platform } = setup(AuditTrailPage);
    await screen.findByRole("table", { name: "Audit trail" });
    await user.type(screen.getByLabelText("Search records"), "ACT");
    await user.click(screen.getByRole("button", { name: "Export CSV" }));
    await waitFor(() => expect(platform.calls.some((c) => c.path === "/api/platform/audit-trail/csv")).toBe(true));
    const csv = platform.calls.find((c) => c.path === "/api/platform/audit-trail/csv")!;
    expect(csv.query.get("reference")).toBe("ACT");
    expect(created).toHaveBeenCalled();
    Reflect.deleteProperty(URL, "createObjectURL");
    Reflect.deleteProperty(URL, "revokeObjectURL");
  });

  it("turns local days into an instant range and words codes", () => {
    const q = trailQuery({ fromDay: "2027-01-06", toDay: "2027-01-06", reference: "  ACT ", module: "" });
    expect(new Date(q.to!).getTime() - new Date(q.from!).getTime()).toBe(24 * 3600 * 1000);
    expect(q.reference).toBe("ACT");
    expect(q.module).toBeUndefined();
    expect(words("audit_trail_export")).toBe("Audit trail export");
    expect(words("workflows")).toBe("Approvals");
    expect(words("copilot")).toBe("Copilot");
    expect(words("create_from_ai_draft")).toBe("Created from an AI draft");
  });
});
