// 024 T1: the create dialogs other modules open, each saving and handing back the new item.
import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider, type ApiClient } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import AddDepartment from "../src/add/AddDepartment";
import AddGroupAudit from "../src/add/AddGroupAudit";
import AddLocation from "../src/add/AddLocation";
import AddPersonSeen from "../src/add/AddPersonSeen";
import { AssociationFormDialog } from "../src/associations/AssociationFormDialog";
import { REQUIRED_FEATURES } from "../src/features";
import { problem } from "./fakeAccess";
import { createFakeChecklists, makeChecklist } from "./fakeChecklists";

const hex = (n: number) => n.toString(16).padStart(32, "0");
const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const page = (items: unknown[]) => json(200, { items, total: items.length, totalPages: 1, page: 1, size: 25 });
const COMPANIES = [
  { id: hex(1), name: "Company One", code: "C1" },
  { id: hex(2), name: "Company Two", code: "C2" },
];
const SITE = { id: hex(301), companyId: hex(1), name: "Bakery Street" };

function open(node: ReactNode, refuse = false) {
  const forms = createFakeChecklists([makeChecklist(1, { name: "Opening checks" }), makeChecklist(2, { name: "Closing checks" })]);
  const posts: { path: string; body: Record<string, unknown> }[] = [];
  const apiClient: ApiClient = {
    async fetch(path, init = {}) {
      const url = new URL(path, "http://fake.invalid");
      const method = (init.method ?? "GET").toUpperCase();
      const body = typeof init.body === "string" ? (JSON.parse(init.body) as Record<string, unknown>) : {};
      if (method === "POST") {
        posts.push({ path: url.pathname, body });
        if (refuse) return problem(409, "duplicate_name", "That name is in use");
        return json(201, { ...body, id: hex(999), name: body.name ?? body.fieldName, label: body.fieldName });
      }
      const known = forms.handle(method, url.pathname, url.searchParams, body);
      if (known) return known;
      if (url.pathname === "/api/platform/departments/icons") return json(200, ["building"]);
      if (url.pathname === `/api/platform/locations/${SITE.id}`) return json(200, SITE);
      if (url.pathname === "/api/platform/locations") return page([SITE]);
      if (url.pathname === "/api/platform/companies") return page(COMPANIES);
      // The hierarchy and the tag options answer with plain lists.
      if (/hierarchy|tag-labels/.test(url.pathname)) return json(200, []);
      return page([]);
    },
  };
  const host = createFakeHost({ features: REQUIRED_FEATURES, apiClient, companies: COMPANIES }).host();
  render(
    <MemoryRouter>
      <HostProvider value={host}>
        <ToastProvider>{node}</ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { posts, user: userEvent.setup() };
}
const submit = (dialog: HTMLElement) => dialog.querySelector<HTMLButtonElement>('button[type="submit"]')!;

describe("dialogs other modules open (024)", () => {
  it("adds a location to the company the page has chosen, which stays fixed", async () => {
    const onAdded = vi.fn();
    const { posts, user } = open(<AddLocation companyId={hex(2)} onClose={vi.fn()} onAdded={onAdded} />);
    const dialog = await screen.findByRole("dialog");
    const company = within(dialog).getByRole("combobox", { name: /Company/ }) as HTMLSelectElement;
    expect([company.value, company.disabled]).toEqual([hex(2), true]);
    await user.type(within(dialog).getByRole("textbox", { name: /^Name/ }), "New site");
    await user.click(submit(dialog));
    await waitFor(() => expect(onAdded).toHaveBeenCalledWith({ id: hex(999), name: "New site", detail: expect.objectContaining({ companyName: "Company Two" }) }));
    expect(posts[0]).toMatchObject({ path: "/api/platform/locations", body: { name: "New site", companyId: hex(2) } });
  });

  it("adds a person seen at the location the page has chosen", async () => {
    const onAdded = vi.fn();
    const { posts, user } = open(<AddPersonSeen locationId={SITE.id} onClose={vi.fn()} onAdded={onAdded} />);
    const dialog = await screen.findByRole("dialog", { name: "Add person seen" });
    await user.type(within(dialog).getByRole("textbox", { name: /^Name/ }), "Cara Lee");
    await user.click(submit(dialog));
    await waitFor(() => expect(onAdded).toHaveBeenCalledWith({ id: hex(999), name: "Cara Lee" }));
    expect(posts[0]!.body.locationIds).toEqual([SITE.id]);
  });

  it("adds a department, and keeps the dialog open when the service refuses", async () => {
    const onAdded = vi.fn();
    const { user } = open(<AddDepartment onClose={vi.fn()} onAdded={onAdded} />, true);
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByRole("textbox", { name: /^Name/ }), "Kitchen");
    await user.click(submit(dialog));
    expect((await within(dialog).findAllByText("That name is in use")).length).toBeGreaterThan(0);
    expect(onAdded).not.toHaveBeenCalled();
  });

  it("opens the group audit form", async () => {
    open(<AddGroupAudit onClose={vi.fn()} onAdded={vi.fn()} />);
    expect(await screen.findByRole("dialog", { name: /group audit/i })).toBeTruthy();
  });
});

describe("Association form", () => {
  it("adds a department, a location and a custom field without losing what is typed", async () => {
    const onSave = vi.fn(async () => undefined);
    const { posts, user } = open(<AssociationFormDialog onClose={vi.fn()} onSave={onSave} />);
    const form = await screen.findByRole("dialog", { name: "Add association" });
    await user.type(within(form).getByRole("textbox", { name: /^Name/ }), "Night shift");
    await user.selectOptions(within(form).getByRole("combobox", { name: /Applies to/ }), "all");
    for (const [button, field, name] of [
      ["Add department", /^Name/, "Kitchen"],
      ["Add location", /^Name/, "New site"],
      ["Add custom field", /^Field name/, "Shift"],
    ] as const) {
      await user.click(within(form).getByRole("button", { name: button }));
      const added = (await screen.findAllByRole("dialog")).at(-1)!;
      expect(added).not.toBe(form);
      await user.type(within(added).getByRole("textbox", { name: field }), name);
      await user.click(submit(added));
      expect(((await within(form).findByRole("checkbox", { name })) as HTMLInputElement).checked).toBe(true);
    }
    expect(posts.map((p) => p.path)).toEqual(["/api/platform/departments", "/api/platform/locations", "/api/platform/custom-fields"]);
    expect((within(form).getByRole("textbox", { name: /^Name/ }) as HTMLInputElement).value).toBe("Night shift");
    // None of the inner saves submitted the association itself.
    expect(onSave).not.toHaveBeenCalled();
  });
});
