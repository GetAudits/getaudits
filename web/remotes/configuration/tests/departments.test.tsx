import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider, type ApiClient } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import type { DepartmentOut } from "../src/api/generated/types.gen";
import { DepartmentsPage } from "../src/departments/DepartmentsPage";
import { REQUIRED_FEATURES } from "../src/features";
import { problem, TAG_LABELS, type Call } from "./fakeAccess";
import { createFakeChecklists, DEPT_BAKERY } from "./fakeChecklists";

const T0 = "2026-12-01T09:00:00Z";
const hex = (n: number) => n.toString(16).padStart(32, "0");
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const ICONS = ["building", "factory", "store", "kitchen"];

function dept(n: number, over: Partial<DepartmentOut> = {}): DepartmentOut {
  return { id: hex(n), name: `Dept ${n}`, icon: "factory", tags: ["north"], status: 1, createdAt: T0, updatedAt: T0, ...over };
}

function fakeDepartments() {
  const rows = [
    dept(1),
    dept(2, { name: "Kitchen", icon: "kitchen", tags: [] }),
    dept(3, { name: "Old", status: 2 }),
    dept(4, { id: DEPT_BAKERY, name: "Bakery", icon: "store", tags: [] }),
  ];
  const checklists = createFakeChecklists();
  const calls: Call[] = [];
  const failures: { method: string; prefix: string; response: () => Response }[] = [];
  let next = 50;
  function handle(method: string, path: string, query: URLSearchParams, body: Record<string, unknown>): Response {
    const failure = failures.findIndex((f) => f.method === method && path.startsWith(f.prefix));
    if (failure >= 0) return failures.splice(failure, 1)[0]!.response();
    if (path.startsWith("/api/forms/")) return checklists.handle(method, path, query, body)!;
    const base = "/api/platform";
    if (method === "GET" && path === `${base}/tag-labels`) return json(200, TAG_LABELS);
    if (method === "GET" && path === `${base}/departments/icons`) return json(200, ICONS);
    if (method === "GET" && path === `${base}/departments`) {
      const status = Number(query.get("status") ?? 1);
      const search = (query.get("search") ?? "").toLowerCase();
      const tag = query.get("tag");
      const items = rows.filter(
        (r) => r.status === status && r.name.toLowerCase().includes(search) && (!tag || r.tags.includes(tag)),
      );
      return json(200, { items, total: items.length, totalPages: 1, page: 1, size: 25 });
    }
    if (method === "POST" && path === `${base}/departments`) {
      const made = dept(next++, body as Partial<DepartmentOut>);
      rows.push(made);
      return json(201, made);
    }
    const m = path.match(/^\/api\/platform\/departments\/([0-9a-f]{32})(\/[a-z]+)?$/);
    if (m) {
      const found = rows.find((r) => r.id === m[1])!;
      if (method === "PUT") return json(200, Object.assign(found, body));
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
  const platform = fakeDepartments();
  const host = createFakeHost({ features, apiClient: platform.apiClient }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter>
      <HostProvider value={host}>
        <ToastProvider>
          <DepartmentsPage />
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { platform, user, ...view };
}

const lastBody = (platform: ReturnType<typeof fakeDepartments>, method: string, path: string) =>
  platform.calls.filter((c) => c.method === method && c.path === path).at(-1)?.body;

describe("Departments", () => {
  it("lists departments with icon and tags, and filters by search and tag", async () => {
    const { platform, user, container } = setup();
    const table = await screen.findByRole("table", { name: "Departments" });
    const row = (await within(table).findByText("Dept 1")).closest("tr")!;
    expect(within(row).getByRole("img", { name: "factory" })).toBeTruthy();
    expect(row.textContent).toContain("north");
    expect(await axe(container)).toHaveNoViolations();
    await user.type(screen.getByRole("searchbox", { name: /Search/ }), "kit");
    await waitFor(() => expect(platform.calls.at(-1)?.query.get("search")).toBe("kit"));
    await user.selectOptions(screen.getByLabelText("Tag"), "north");
    await waitFor(() => expect(platform.calls.at(-1)?.query.get("tag")).toBe("north"));
  });

  it("creates a department with a built-in icon and catalogue tags", async () => {
    const { platform, user } = setup();
    await user.click(await screen.findByRole("button", { name: "Add department" }));
    const dialog = await screen.findByRole("dialog", { name: "Add department" });
    await user.type(within(dialog).getByLabelText(/Name/), "Bakery");
    await user.click(await within(dialog).findByRole("radio", { name: "store" }));
    const tags = within(dialog).getByRole("combobox", { name: /Tags/ });
    await waitFor(() => expect(dialog.querySelectorAll("datalist option").length).toBeGreaterThan(0));
    await user.type(tags, "night{Enter}");
    await user.click(within(dialog).getByRole("button", { name: "Create department" }));
    await waitFor(() =>
      expect(lastBody(platform, "POST", "/api/platform/departments")).toEqual({ name: "Bakery", icon: "store", tags: ["night"] }),
    );
  });

  it("shows a duplicate name on the field", async () => {
    const { platform, user } = setup();
    platform.failNext("POST", "/api/platform/departments", () =>
      problem(409, "duplicate_name", "A department with this name already exists"),
    );
    await user.click(await screen.findByRole("button", { name: "Add department" }));
    const dialog = await screen.findByRole("dialog", { name: "Add department" });
    await user.type(within(dialog).getByLabelText(/Name/), "Kitchen");
    await user.click(within(dialog).getByRole("button", { name: "Create department" }));
    expect(await within(dialog).findByText(/already exists/)).toBeTruthy();
  });

  it("edits, archives after confirming, and restores from the archived list", async () => {
    const { platform, user } = setup();
    await user.click(await screen.findByRole("button", { name: "Actions for Dept 1" }));
    await user.click(await screen.findByRole("button", { name: "Edit Dept 1" }));
    const dialog = await screen.findByRole("dialog", { name: "Edit Dept 1" });
    await user.click(await within(dialog).findByRole("radio", { name: "kitchen" }));
    await user.click(within(dialog).getByRole("button", { name: "Save changes" }));
    await waitFor(() =>
      expect(lastBody(platform, "PUT", `/api/platform/departments/${hex(1)}`)).toMatchObject({ icon: "kitchen" }),
    );
    await user.click(await screen.findByRole("button", { name: "Actions for Dept 1" }));
    await user.click(await screen.findByRole("button", { name: "Archive Dept 1" }));
    const confirm = await screen.findByRole("dialog", { name: "Archive department?" });
    await user.click(within(confirm).getByRole("button", { name: "Archive" }));
    await waitFor(() =>
      expect(platform.calls.some((c) => c.path === `/api/platform/departments/${hex(1)}/archive`)).toBe(true),
    );
    await user.click(screen.getByRole("button", { name: "Archived" }));
    await user.click(await screen.findByRole("button", { name: "Restore Old" }));
    await waitFor(() =>
      expect(platform.calls.some((c) => c.path === `/api/platform/departments/${hex(3)}/restore`)).toBe(true),
    );
  });

  it("lists a department's checklists, adds some and removes one (FR-002-32)", async () => {
    const { platform, user, container } = setup({
      ...REQUIRED_FEATURES,
      "feat:checklists": ["checklist:portal:view", "checklist:portal:edit"],
    });
    await user.click(await screen.findByRole("button", { name: "Actions for Bakery" }));
    await user.click(await screen.findByRole("button", { name: "Checklists in Bakery" }));
    const dialog = await screen.findByRole("dialog", { name: "Checklists in Bakery" });
    expect(await within(dialog).findByText("Opening checks")).toBeTruthy();
    expect(within(dialog).queryByText("Fire safety")).toBeNull();
    expect(await axe(container)).toHaveNoViolations();

    await user.click(within(dialog).getByRole("button", { name: "Add checklists" }));
    const add = within(dialog).getByRole("group", { name: "Add checklists" });
    await user.click(await within(add).findByRole("checkbox", { name: "Fire safety" }));
    await user.click(within(add).getByRole("button", { name: "Add 1 to department" }));
    await waitFor(() =>
      expect(lastBody(platform, "POST", "/api/forms/checklists/bulk")).toMatchObject({
        ids: [hex(0xc003)],
        departmentId: DEPT_BAKERY,
      }),
    );
    expect(await screen.findByText("1 added to Bakery")).toBeTruthy();
    expect(await within(dialog).findByText("Fire safety")).toBeTruthy();

    await user.click(within(dialog).getByRole("button", { name: "Remove Opening checks" }));
    await waitFor(() => {
      const put = lastBody(platform, "PUT", `/api/forms/checklists/${hex(0xc001)}`) as { departmentIds?: string[] } | undefined;
      expect(put?.departmentIds).toEqual([]);
    });
    expect(await screen.findByText("Opening checks removed from Bakery")).toBeTruthy();
  });

  it("lets a checklist viewer see but not change a department's checklists", async () => {
    const { user } = setup({ ...REQUIRED_FEATURES, "feat:checklists": ["checklist:portal:view"] });
    await user.click(await screen.findByRole("button", { name: "Actions for Bakery" }));
    await user.click(await screen.findByRole("button", { name: "Checklists in Bakery" }));
    const dialog = await screen.findByRole("dialog", { name: "Checklists in Bakery" });
    expect(await within(dialog).findByText("Opening checks")).toBeTruthy();
    expect(within(dialog).queryByRole("button", { name: /^Remove / })).toBeNull();
    expect(within(dialog).queryByRole("button", { name: "Add checklists" })).toBeNull();
  });

  it("offers no checklists button without checklist access", async () => {
    const { user } = setup();
    await screen.findByText("Bakery");
    await user.click(screen.getByRole("button", { name: "Actions for Bakery" }));
    expect(screen.queryByRole("button", { name: "Checklists in Bakery" })).toBeNull();
  });

  it("offers no changes to a view-only admin", async () => {
    setup({ "feat:departments": ["department:portal:view"] });
    await screen.findByRole("table", { name: "Departments" });
    expect(screen.queryByRole("button", { name: "Add department" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Edit Dept 1" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Actions for Dept 1" })).toBeNull();
  });
});
