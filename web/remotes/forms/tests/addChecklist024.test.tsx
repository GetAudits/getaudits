// 024 T2 (FR-024-05): a template becomes a published checklist in one dialog.
import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider, type ApiClient } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import type { AddDialogProps } from "@getaudits/ui-parts/add";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { REQUIRED_FEATURES } from "../src/features";
import AddChecklist from "../src/library/AddChecklist";
import { ChecklistDetailsDialog } from "../src/library/ChecklistDetailsDialog";
import { useLookups } from "../src/shared/useLookups";
import { expectNoAxeViolations } from "./a11y";
import { checklist, hex, json, LOOKUPS, problem } from "./fakeForms";

const card = (id: string, name: string) => ({ id, name, industry: "food", industryLabel: "Food", description: `About ${name}`, questionCount: 12, sectionCount: 3, standardNamed: false, version: 1 });
const CARDS = [card("kitchen", "Kitchen close down"), card("site", "Site inspection")];

function open(node: ReactNode, modules = {}) {
  const calls: { method: string; path: string; body: Record<string, unknown> }[] = [];
  const refusals: (() => Response)[] = [];
  const apiClient: ApiClient = {
    async fetch(path, init = {}) {
      const url = new URL(path, "http://fake.invalid");
      const method = (init.method ?? "GET").toUpperCase();
      const body = typeof init.body === "string" ? (JSON.parse(init.body) as Record<string, unknown>) : {};
      calls.push({ method, path: url.pathname, body });
      if (url.pathname === "/api/platform/lookups") return json(200, LOOKUPS);
      if (url.pathname === "/api/forms/library/templates") {
        const items = CARDS.filter((c) => c.name.toLowerCase().includes((url.searchParams.get("search") ?? "").toLowerCase()));
        return json(200, { items, total: items.length, page: 1, size: 24, totalPages: 1 });
      }
      if (url.pathname.endsWith("/publish")) return refusals.shift()?.() ?? json(200, checklist(77));
      if (url.pathname.endsWith("/versions")) return json(200, [{ id: hex(702) }, { id: hex(701) }]);
      if (url.pathname.endsWith("/use")) return json(201, checklist(77, { name: String(body.name) }));
      return problem(404, "not_found", "Not found");
    },
  };
  const host = createFakeHost({ features: { ...REQUIRED_FEATURES, "feat:departments": ["department:portal:create", "tag:portal:create"] }, apiClient, modules }).host();
  const view = render(
    <MemoryRouter>
      <HostProvider value={host}>
        <ToastProvider>{node}</ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { calls, refusals, view, user: userEvent.setup() };
}
const posts = (calls: { method: string; path: string }[]) => calls.filter((c) => c.method === "POST").map((c) => c.path);

describe("Add checklist", () => {
  it("AC-024-02: names it after the template, makes it and publishes it", async () => {
    const onAdded = vi.fn();
    const { calls, user } = open(<AddChecklist onClose={vi.fn()} onAdded={onAdded} />);
    const dialog = await screen.findByRole("dialog", { name: "Add checklist" });
    await user.click(within(dialog).getByRole("button", { name: "Add checklist" }));
    expect((await within(dialog).findAllByText("Choose a template")).length).toBeGreaterThan(0);
    await user.click(await within(dialog).findByRole("radio", { name: /Kitchen close down/ }));
    expect((within(dialog).getByRole("textbox", { name: /Checklist name/ }) as HTMLInputElement).value).toBe("Kitchen close down");
    await expectNoAxeViolations(dialog);
    await user.click(within(dialog).getByRole("button", { name: "Add checklist" }));
    await waitFor(() => expect(onAdded).toHaveBeenCalledWith({ id: checklist(77).id, name: "Kitchen close down", detail: { versionId: hex(702) } }));
    expect(posts(calls)).toEqual(["/api/forms/library/templates/kitchen/use", `/api/forms/checklists/${checklist(77).id}/publish`]);
  });

  it("publishes again after a failure without making a second checklist", async () => {
    const onAdded = vi.fn();
    const { calls, refusals, user } = open(<AddChecklist onClose={vi.fn()} onAdded={onAdded} />);
    refusals.push(() => problem(500, "internal", "Something broke"));
    await user.click(await screen.findByRole("radio", { name: /Site inspection/ }));
    await user.click(screen.getByRole("button", { name: "Add checklist" }));
    await user.click(await screen.findByRole("button", { name: "Publish checklist" }));
    await waitFor(() => expect(onAdded).toHaveBeenCalled());
    expect(posts(calls).filter((p) => p.endsWith("/use"))).toHaveLength(1);
  });

  it("forgets a chosen template that a search takes off the list", async () => {
    const { user } = open(<AddChecklist onClose={vi.fn()} onAdded={vi.fn()} />);
    await user.click(await screen.findByRole("radio", { name: /Kitchen close down/ }));
    await user.type(screen.getByRole("searchbox", { name: "Search templates" }), "site");
    await waitFor(() => expect(screen.queryByRole("radio", { name: /Kitchen/ })).toBeNull());
    expect((screen.getByRole("radio", { name: /Site inspection/ }) as HTMLInputElement).checked).toBe(false);
  });
});

describe("Checklist details", () => {
  it("adds a department in place and saves the checklist in it", async () => {
    const onSave = vi.fn(async () => undefined);
    const AddDepartment = ({ onAdded }: AddDialogProps) => (
      <button type="button" onClick={() => onAdded({ id: hex(555), name: "Night team" })}>
        Save department
      </button>
    );
    const Page = () => <ChecklistDetailsDialog lookups={useLookups()} submitLabel="Create" onClose={vi.fn()} onSave={onSave} />;
    const { user } = open(<Page />, { "configuration/AddDepartment": { default: AddDepartment } });
    await user.type(await screen.findByRole("textbox", { name: /^Name/ }), "Closing");
    await user.click(screen.getByRole("button", { name: "Add department" }));
    await user.click(await screen.findByRole("button", { name: "Save department" }));
    expect(await screen.findByText("Night team")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Create" }));
    await waitFor(() => expect(onSave).toHaveBeenCalledWith(expect.objectContaining({ name: "Closing", departmentIds: [hex(555)] })));
  });

  it("adds a tag from what was typed in the tag box, and saves the checklist with it", async () => {
    const onSave = vi.fn(async () => undefined);
    const AddTag = ({ initialName, onAdded }: AddDialogProps & { initialName?: string }) => (
      <button type="button" onClick={() => onAdded({ id: hex(556), name: `Risk: ${initialName}` })}>
        Save tag
      </button>
    );
    const Page = () => <ChecklistDetailsDialog lookups={useLookups()} submitLabel="Create" onClose={vi.fn()} onSave={onSave} />;
    const { user } = open(<Page />, { "configuration/AddTag": { default: AddTag } });
    await user.type(await screen.findByRole("textbox", { name: /^Name/ }), "Closing");
    await user.type(screen.getByLabelText("Tags"), "High");
    await user.click(screen.getByRole("button", { name: 'Add tag "High"' }));
    await user.click(await screen.findByRole("button", { name: "Save tag" }));
    expect(await screen.findByText("Risk: High")).toBeTruthy();
    expect((screen.getByLabelText("Tags") as HTMLInputElement).value).toBe("");
    await user.click(screen.getByRole("button", { name: "Create" }));
    await waitFor(() => expect(onSave).toHaveBeenCalledWith(expect.objectContaining({ tagIds: [hex(556)] })));
  });
});
