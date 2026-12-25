import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider, type ApiClient } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import type { CustomFieldOut } from "../src/api/generated/types.gen";
import { CustomFieldsPage } from "../src/custom-fields/CustomFieldsPage";
import { REQUIRED_FEATURES } from "../src/features";
import { problem, type Call } from "./fakeAccess";

const T0 = "2026-12-01T09:00:00Z";
const hex = (n: number) => n.toString(16).padStart(32, "0");
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

function field(n: number, over: Partial<CustomFieldOut> = {}): CustomFieldOut {
  const base: CustomFieldOut = {
    id: hex(n),
    fieldName: `field_${n}`,
    displayName: null,
    label: `field_${n}`,
    fieldType: "text",
    options: [],
    defaultValue: null,
    mandatory: false,
    showInApp: true,
    status: 1,
    createdAt: T0,
    updatedAt: T0,
  };
  const merged = { ...base, ...over };
  return { ...merged, label: merged.displayName || merged.fieldName };
}

function fakeFields() {
  const rows = [
    field(1, { displayName: "Shift lead", mandatory: true, associations: [{ id: hex(901), name: "Night shift" }] }),
    field(2, { fieldType: "single_choice", options: ["Red", "Blue"] }),
  ];
  const calls: Call[] = [];
  const failures: { method: string; prefix: string; response: () => Response }[] = [];
  let next = 50;
  function handle(method: string, path: string, query: URLSearchParams, body: Record<string, unknown>): Response {
    const failure = failures.findIndex((f) => f.method === method && path.startsWith(f.prefix));
    if (failure >= 0) return failures.splice(failure, 1)[0]!.response();
    if (method === "GET" && path === "/api/platform/associations") {
      const items = [{ id: hex(901), name: "Night shift" }];
      return json(200, { items, total: items.length, totalPages: 1, page: 1, size: 100 });
    }
    const base = "/api/platform/custom-fields";
    if (method === "GET" && path === base) {
      const status = Number(query.get("status") ?? 1);
      const association = query.get("associationId");
      const items = rows.filter(
        (r) => r.status === status && (!association || (r.associations ?? []).some((a) => a.id === association)),
      );
      return json(200, { items, total: items.length, totalPages: 1, page: 1, size: 25 });
    }
    if (method === "POST" && path === base) {
      const made = field(next++, body as Partial<CustomFieldOut>);
      rows.push(made);
      return json(201, made);
    }
    const m = path.match(/^\/api\/platform\/custom-fields\/([0-9a-f]{32})(\/[a-z]+)?$/);
    if (m) {
      const found = rows.find((r) => r.id === m[1])!;
      if (method === "PUT") {
        Object.assign(found, body);
        found.label = found.displayName || found.fieldName;
        return json(200, found);
      }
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
  const platform = fakeFields();
  const host = createFakeHost({ features, apiClient: platform.apiClient }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter>
      <HostProvider value={host}>
        <ToastProvider>
          <CustomFieldsPage />
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { platform, user, ...view };
}

const lastBody = (platform: ReturnType<typeof fakeFields>, method: string, path: string) =>
  platform.calls.filter((c) => c.method === method && c.path === path).at(-1)?.body;

describe("Custom fields", () => {
  it("lists fields with display name or field name, type, mandatory and in app, and filters", async () => {
    const { platform, user, container } = setup();
    const table = await screen.findByRole("table", { name: "Custom fields" });
    const first = (await within(table).findByText("field_1")).closest("tr")!;
    expect(first.textContent).toContain("Shift lead");
    expect(first.textContent).toContain("Text");
    expect(first.textContent).toContain("Yes");
    expect(await axe(container)).toHaveNoViolations();
    await user.selectOptions(screen.getByLabelText("Type"), "number");
    await waitFor(() => expect(platform.calls.at(-1)?.query.get("fieldType")).toBe("number"));
    await user.selectOptions(screen.getByLabelText("Mandatory"), "true");
    await waitFor(() => expect(platform.calls.at(-1)?.query.get("mandatory")).toBe("true"));
    await user.selectOptions(screen.getByLabelText("In app"), "false");
    await waitFor(() => expect(platform.calls.at(-1)?.query.get("showInApp")).toBe("false"));
  });

  it("creates a single choice field with options and a default", async () => {
    const { platform, user } = setup();
    await user.click(await screen.findByRole("button", { name: "Add custom field" }));
    const dialog = await screen.findByRole("dialog", { name: "Add custom field" });
    await user.type(within(dialog).getByLabelText(/Field name/), "colour");
    await user.selectOptions(within(dialog).getByLabelText(/^Type/), "single_choice");
    await user.type(within(dialog).getByRole("textbox", { name: /Options/ }), "Red{Enter}Blue{Enter}");
    await user.selectOptions(within(dialog).getByLabelText(/Default value/), "Blue");
    await user.click(within(dialog).getByLabelText("Mandatory"));
    await user.click(within(dialog).getByRole("button", { name: "Create field" }));
    await waitFor(() =>
      expect(lastBody(platform, "POST", "/api/platform/custom-fields")).toEqual({
        fieldName: "colour",
        displayName: null,
        fieldType: "single_choice",
        options: ["Red", "Blue"],
        defaultValue: "Blue",
        mandatory: true,
        showInApp: true,
      }),
    );
  });

  it("asks for options on a list field and sends nothing", async () => {
    const { platform, user } = setup();
    await user.click(await screen.findByRole("button", { name: "Add custom field" }));
    const dialog = await screen.findByRole("dialog", { name: "Add custom field" });
    await user.type(within(dialog).getByLabelText(/Field name/), "size");
    await user.selectOptions(within(dialog).getByLabelText(/^Type/), "multi_choice");
    await user.click(within(dialog).getByRole("button", { name: "Create field" }));
    expect(await within(dialog).findByText("Add at least one option")).toBeTruthy();
    expect(platform.calls.some((c) => c.method === "POST")).toBe(false);
  });

  it("shows a duplicate field name on the field (AC-002-19)", async () => {
    const { platform, user } = setup();
    platform.failNext("POST", "/api/platform/custom-fields", () =>
      problem(409, "duplicate_field_name", "A custom field with this field name already exists", { field: "fieldName" }),
    );
    await user.click(await screen.findByRole("button", { name: "Add custom field" }));
    const dialog = await screen.findByRole("dialog", { name: "Add custom field" });
    await user.type(within(dialog).getByLabelText(/Field name/), "field_1");
    await user.click(within(dialog).getByRole("button", { name: "Create field" }));
    const input = within(dialog).getByLabelText(/Field name/);
    await waitFor(() => expect(input.getAttribute("aria-invalid")).toBe("true"));
    expect(within(dialog).getByText(/already exists/)).toBeTruthy();
  });

  it("edits without changing the type, archives after confirming and restores", async () => {
    const { platform, user } = setup();
    await user.click(await screen.findByRole("button", { name: "Actions for field_2" }));
    await user.click(await screen.findByRole("button", { name: "Edit field_2" }));
    const dialog = await screen.findByRole("dialog", { name: "Edit field_2" });
    expect((within(dialog).getByLabelText(/^Type/) as HTMLSelectElement).disabled).toBe(true);
    await user.type(within(dialog).getByLabelText(/Display name/), "Colour");
    await user.click(within(dialog).getByRole("button", { name: "Save changes" }));
    await waitFor(() =>
      expect(lastBody(platform, "PUT", `/api/platform/custom-fields/${hex(2)}`)).toMatchObject({ displayName: "Colour", fieldType: "single_choice" }),
    );
    await user.click(await screen.findByRole("button", { name: "Actions for field_1" }));
    await user.click(await screen.findByRole("button", { name: "Archive field_1" }));
    const confirm = await screen.findByRole("dialog", { name: "Archive custom field?" });
    await user.click(within(confirm).getByRole("button", { name: "Archive" }));
    await waitFor(() =>
      expect(platform.calls.some((c) => c.path === `/api/platform/custom-fields/${hex(1)}/archive`)).toBe(true),
    );
    await user.click(screen.getByRole("button", { name: "Archived" }));
    await user.click(await screen.findByRole("button", { name: "Restore field_1" }));
    await waitFor(() =>
      expect(platform.calls.some((c) => c.path === `/api/platform/custom-fields/${hex(1)}/restore`)).toBe(true),
    );
  });

  it("names each field's associations and filters by one (002 T20)", async () => {
    const { platform, user } = setup();
    const table = await screen.findByRole("table", { name: "Custom fields" });
    expect((await within(table).findByText("Shift lead")).closest("tr")!.textContent).toContain("Night shift");
    await user.click(await screen.findByRole("button", { name: /^Association(:|$)/, expanded: false }));
    await user.selectOptions(screen.getByRole("combobox", { name: "Association" }), hex(901));
    await waitFor(() => expect(platform.calls.at(-1)?.query.get("associationId")).toBe(hex(901)));
    await waitFor(() => expect(within(table).queryByText("field_2")).toBeNull());
  });

  it("hides associations from an admin who cannot view them", async () => {
    setup({ "feat:custom_fields": ["custom_field:portal:view"] });
    await screen.findByRole("table", { name: "Custom fields" });
    expect(screen.queryByRole("columnheader", { name: "Associations" })).toBeNull();
    expect(screen.queryByRole("button", { name: /^Association(:|$)/, expanded: false })).toBeNull();
    expect(screen.queryByRole("combobox", { name: "Association" })).toBeNull();
  });

  it("offers no changes to a view-only admin", async () => {
    setup({ "feat:custom_fields": ["custom_field:portal:view"] });
    await screen.findByRole("table", { name: "Custom fields" });
    expect(screen.queryByRole("button", { name: "Add custom field" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Edit field_1" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Actions for field_1" })).toBeNull();
  });
});
