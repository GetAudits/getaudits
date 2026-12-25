import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider, type ApiClient } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import type { AssociationOut } from "../src/api/generated/types.gen";
import { AssociationsPage } from "../src/associations/AssociationsPage";
import { REQUIRED_FEATURES } from "../src/features";
import { problem, type Call } from "./fakeAccess";
import { createFakeChecklists, DEPT_BAKERY, TAG_FOOD } from "./fakeChecklists";

const T0 = "2026-12-01T09:00:00Z";
const hex = (n: number) => n.toString(16).padStart(32, "0");
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const page = (items: unknown[]) => json(200, { items, total: items.length, totalPages: 1, page: 1, size: 25 });

const COMPANIES = [
  { id: hex(1), name: "Company One", code: "C1", description: null, status: 1, createdAt: T0, updatedAt: T0 },
  { id: hex(2), name: "Company Two", code: "C2", description: null, status: 1, createdAt: T0, updatedAt: T0 },
];
const LOCATIONS = [
  { id: hex(301), companyId: hex(1), name: "Bakery Street" },
  { id: hex(302), companyId: hex(1), name: "Harbour Store" },
];
const FIELDS = [
  { id: hex(401), fieldName: "shift", displayName: "Shift", label: "Shift", fieldType: "text", options: [], defaultValue: null, mandatory: false, showInApp: true, status: 1, createdAt: T0, updatedAt: T0 },
];

function association(n: number, over: Partial<AssociationOut> = {}): AssociationOut {
  return {
    id: hex(900 + n),
    name: `Association ${n}`,
    appliesTo: "locations",
    checklistIds: [hex(0xc001)],
    checklistDepartmentIds: [],
    checklistTagIds: [],
    company: { id: hex(1), name: "Company One" },
    locations: [{ id: hex(301), name: "Bakery Street" }],
    customFields: [],
    status: 1,
    createdAt: T0,
    updatedAt: T0,
    ...over,
  };
}

function fakePlatform() {
  const rows = [association(1), association(2, { appliesTo: "all", company: null, customFields: [{ id: hex(401), label: "Shift" }] })];
  const checklists = createFakeChecklists();
  const calls: Call[] = [];
  const failures: { method: string; prefix: string; response: () => Response }[] = [];
  let next = 50;
  function handle(method: string, path: string, query: URLSearchParams, body: Record<string, unknown>): Response {
    const failure = failures.findIndex((f) => f.method === method && path.startsWith(f.prefix));
    if (failure >= 0) return failures.splice(failure, 1)[0]!.response();
    const forms = checklists.handle(method, path, query, body);
    if (forms) return forms;
    if (method === "GET" && path === "/api/platform/companies") return page(COMPANIES);
    if (method === "GET" && path === "/api/platform/custom-fields") return page(FIELDS);
    if (method === "GET" && path === "/api/platform/departments") {
      return page([{ id: DEPT_BAKERY, name: "Bakery", icon: "store", tags: [], status: 1, createdAt: T0, updatedAt: T0 }]);
    }
    if (method === "GET" && path === "/api/platform/locations") {
      const search = (query.get("search") ?? "").toLowerCase();
      const company = query.get("company_id");
      return page(LOCATIONS.filter((l) => l.name.toLowerCase().includes(search) && (!company || l.companyId === company)));
    }
    const base = "/api/platform/associations";
    if (method === "GET" && path === base) {
      const status = Number(query.get("status") ?? 1);
      return page(rows.filter((r) => r.status === status));
    }
    const toOut = (b: Record<string, unknown>, id: string): AssociationOut =>
      association(0, {
        id,
        name: (b.name as string | null) || "Shift",
        appliesTo: b.appliesTo as string,
        checklistIds: b.checklistIds as string[],
        checklistDepartmentIds: b.checklistDepartmentIds as string[],
        checklistTagIds: b.checklistTagIds as string[],
        company: COMPANIES.find((c) => c.id === b.companyId) ?? null,
        locations: LOCATIONS.filter((l) => (b.locationIds as string[]).includes(l.id)),
        customFields: FIELDS.filter((f) => (b.customFieldIds as string[]).includes(f.id)).map((f) => ({ id: f.id, label: f.label })),
      });
    if (method === "POST" && path === base) {
      const made = toOut(body, hex(next++));
      if (rows.some((r) => r.name.toLowerCase() === made.name.toLowerCase())) made.name = `${made.name} (2)`;
      rows.push(made);
      return json(201, made);
    }
    const m = path.match(/^\/api\/platform\/associations\/([0-9a-f]{32})(\/[a-z]+)?$/);
    if (m) {
      const found = rows.find((r) => r.id === m[1])!;
      if (method === "PUT") return json(200, Object.assign(found, toOut(body, found.id)));
      if (m[2] === "/archive") return json(200, Object.assign(found, { status: 2 }));
      if (m[2] === "/restore") return json(200, Object.assign(found, { status: 1 }));
    }
    return problem(404, "not_found", `No fake route for ${method} ${path}`);
  }
  const apiClient: ApiClient = {
    async fetch(path, init = {}) {
      const url = new URL(path, "http://fake.invalid");
      const method = (init.method ?? "GET").toUpperCase();
      const body = typeof init.body === "string" ? JSON.parse(init.body) : {};
      calls.push({ method, path: url.pathname, query: url.searchParams, body });
      return handle(method, url.pathname, url.searchParams, body);
    },
  };
  return {
    apiClient,
    calls,
    failNext: (method: string, prefix: string, response: () => Response) => failures.push({ method, prefix, response }),
  };
}

function setup(features: Record<string, string[]> = REQUIRED_FEATURES) {
  const platform = fakePlatform();
  const host = createFakeHost({
    features: { ...features, "feat:checklists": ["checklist:portal:view", "checklist:portal:edit"] },
    apiClient: platform.apiClient,
    companies: [{ id: hex(1), name: "Company One", code: "C1" }],
  }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter>
      <HostProvider value={host}>
        <ToastProvider>
          <AssociationsPage />
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { platform, user, ...view };
}

const lastBody = (platform: ReturnType<typeof fakePlatform>, method: string, path: string) =>
  platform.calls.filter((c) => c.method === method && c.path === path).at(-1)?.body;

describe("Associations (FR-002-40 to 43)", () => {
  it("lists name, company, locations, scope and custom fields, and filters", async () => {
    const { platform, user, container } = setup();
    const table = await screen.findByRole("table", { name: "Associations" });
    const first = (await within(table).findByText("Association 1")).closest("tr")!;
    expect(first.textContent).toContain("Company One");
    expect(first.textContent).toContain("Bakery Street");
    expect(first.textContent).toContain("Checklists and locations");
    const second = within(table).getByText("Association 2").closest("tr")!;
    expect(second.textContent).toContain("All companies");
    expect(second.textContent).toContain("Shift");
    expect(await axe(container)).toHaveNoViolations();
    await user.selectOptions(screen.getByLabelText("Applies to"), "all");
    await waitFor(() => expect(platform.calls.at(-1)?.query.get("appliesTo")).toBe("all"));
    await user.selectOptions(await screen.findByLabelText("Custom field"), hex(401));
    await waitFor(() => expect(platform.calls.at(-1)?.query.get("customFieldId")).toBe(hex(401)));
  });

  it("refuses an association without a checklist before saving (AC-002-21)", async () => {
    const { platform, user } = setup();
    await user.click(await screen.findByRole("button", { name: "Add association" }));
    const dialog = await screen.findByRole("dialog", { name: "Add association" });
    await user.click(await within(dialog).findByRole("checkbox", { name: "Bakery Street" }));
    await user.click(within(dialog).getByRole("button", { name: "Create association" }));
    expect(await within(dialog).findByText("Choose at least one checklist, department or tag")).toBeTruthy();
    expect(platform.calls.some((c) => c.method === "POST" && c.path === "/api/platform/associations")).toBe(false);
  });

  it("creates one with checklists by id and department, and shows the numbered name (AC-002-22)", async () => {
    const { platform, user } = setup();
    await user.click(await screen.findByRole("button", { name: "Add association" }));
    const dialog = await screen.findByRole("dialog", { name: "Add association" });
    await user.type(within(dialog).getByLabelText(/^Name/), "Association 1");
    await user.click(await within(dialog).findByRole("checkbox", { name: "Fire safety" }));
    const byDept = within(dialog).getByRole("group", { name: "Checklists by department" });
    await user.click(await within(byDept).findByRole("checkbox", { name: "Bakery" }));
    await user.click(await within(dialog).findByRole("checkbox", { name: "Harbour Store" }));
    await user.click(within(dialog).getByRole("button", { name: "Create association" }));
    await waitFor(() =>
      expect(lastBody(platform, "POST", "/api/platform/associations")).toEqual({
        name: "Association 1",
        appliesTo: "locations",
        companyId: hex(1),
        locationIds: [hex(302)],
        customFieldIds: [],
        checklistIds: [hex(0xc003)],
        checklistDepartmentIds: [DEPT_BAKERY],
        checklistTagIds: [],
      }),
    );
    expect(await screen.findByText("Association 1 (2) created")).toBeTruthy();
  });

  it("shows a refused location on the locations field", async () => {
    const { platform, user } = setup();
    platform.failNext("POST", "/api/platform/associations", () =>
      problem(422, "invalid_location", "Choose active locations of the chosen company", { field: "locationIds" }),
    );
    await user.click(await screen.findByRole("button", { name: "Add association" }));
    const dialog = await screen.findByRole("dialog", { name: "Add association" });
    await user.click(await within(dialog).findByRole("checkbox", { name: "Fire safety" }));
    await user.click(await within(dialog).findByRole("checkbox", { name: "Bakery Street" }));
    await user.click(within(dialog).getByRole("button", { name: "Create association" }));
    expect(await within(dialog).findByText("Choose active locations of the chosen company")).toBeTruthy();
  });

  it("asks for custom fields when the scope includes them, and archives after confirming", async () => {
    const { platform, user } = setup();
    await user.click(await screen.findByRole("button", { name: "Add association" }));
    const dialog = await screen.findByRole("dialog", { name: "Add association" });
    await user.selectOptions(within(dialog).getByLabelText(/^Applies to/), "custom_fields");
    await user.click(await within(dialog).findByRole("checkbox", { name: "Fire safety" }));
    await user.click(within(dialog).getByRole("button", { name: "Create association" }));
    expect(await within(dialog).findByText("Choose at least one custom field")).toBeTruthy();
    await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
    await user.click(await screen.findByRole("button", { name: "Actions for Association 1" }));
    await user.click(await screen.findByRole("button", { name: "Archive Association 1" }));
    await user.click(within(await screen.findByRole("dialog", { name: "Archive association?" })).getByRole("button", { name: "Archive" }));
    await waitFor(() =>
      expect(platform.calls.some((c) => c.path === `/api/platform/associations/${hex(901)}/archive`)).toBe(true),
    );
  });

  it("shows how each picks checklists and filters by a checklist, its departments and tags", async () => {
    const { platform, user } = setup();
    const table = await screen.findByRole("table", { name: "Associations" });
    expect((await within(table).findByText("Association 1")).closest("tr")!.textContent).toContain("1 checklist");
    await user.click(await screen.findByRole("button", { name: /^Checklist(:|$)/, expanded: false }));
    await user.selectOptions(screen.getByRole("combobox", { name: "Checklist" }), hex(0xc001));
    await waitFor(() => {
      const q = platform.calls.filter((c) => c.path === "/api/platform/associations").at(-1)!.query;
      expect(q.get("checklistId")).toBe(hex(0xc001));
      expect(q.getAll("checklistDepartmentId")).toEqual([DEPT_BAKERY]);
      expect(q.getAll("checklistTagId")).toEqual([TAG_FOOD]);
    });
  });

  it("hides changes from people who may only view", async () => {
    setup({ "feat:associations": ["association:portal:view"] });
    await screen.findByRole("table", { name: "Associations" });
    expect(screen.queryByRole("button", { name: "Add association" })).toBeNull();
    expect(screen.queryByRole("button", { name: /^Edit / })).toBeNull();
    expect(screen.queryByRole("button", { name: /^Actions for / })).toBeNull();
  });
});
