// 024 T6: tags, custom fields and hierarchy nodes are added from the form that needs them.
import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider, type ApiClient } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import AddNode from "../src/add/AddNode";
import AddTag from "../src/add/AddTag";
import { DepartmentFormDialog } from "../src/departments/DepartmentFormDialog";
import { REQUIRED_FEATURES } from "../src/features";
import { problem } from "./fakeAccess";

const hex = (n: number) => n.toString(16).padStart(32, "0");
const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const ROOT = { id: hex(50), name: "Company", code: "ROOT", hierarchyType: "root", hierarchyTypeId: hex(60), hierarchyTypeName: "Root", parentId: null, path: "", status: 1, tags: [], childCount: 0, locationCount: 0 };

function open(node: ReactNode, { categories = [] as { id: string; name: string }[], refuseTag = 0, failLoads = 0, features = REQUIRED_FEATURES as Record<string, string[]> } = {}) {
  const posts: { path: string; body: Record<string, unknown> }[] = [];
  let refusals = refuseTag;
  let failures = failLoads;
  const apiClient: ApiClient = {
    async fetch(path, init = {}) {
      const url = new URL(path, "http://fake.invalid");
      if ((init.method ?? "GET").toUpperCase() === "POST") {
        const body = JSON.parse(init.body as string) as Record<string, unknown>;
        posts.push({ path: url.pathname, body });
        if (url.pathname.endsWith("/tags") && refusals-- > 0) return problem(409, "duplicate_name", "That tag exists");
        return json(201, { ...body, id: hex(900 + posts.length), hierarchyTypeName: "Region" });
      }
      if (url.pathname.endsWith("/tag-categories") && failures-- > 0) return problem(500, "internal", "Something broke");
      if (url.pathname.endsWith("/tag-categories")) return json(200, categories.map((c) => ({ ...c, status: 1, tags: [] })));
      if (url.pathname.endsWith("/departments/icons")) return json(200, ["building"]);
      if (url.pathname.endsWith("/tag-labels")) return json(200, ["Region: North"]);
      if (url.pathname.endsWith("/hierarchy")) return json(200, [ROOT]);
      return json(200, []);
    },
  };
  const host = createFakeHost({ features, apiClient }).host();
  render(
    <MemoryRouter>
      <HostProvider value={host}>
        <ToastProvider>{node}</ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { posts, user: userEvent.setup() };
}

describe("add a tag in place (024)", () => {
  it("makes the first category and its tag together, from what was typed", async () => {
    const onAdded = vi.fn();
    const { posts, user } = open(<AddTag initialName="Risk: High" onClose={vi.fn()} onAdded={onAdded} />);
    await screen.findByDisplayValue("Risk");
    expect(screen.getByDisplayValue("High")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Create tag" }));
    await waitFor(() => expect(onAdded).toHaveBeenCalledWith({ id: hex(902), name: "Risk: High" }));
    expect(posts.map((p) => p.path.split("/").pop())).toEqual(["tag-categories", "tags"]);
  });

  it("asks for a category, and does not make the new one twice when the tag is refused", async () => {
    const onAdded = vi.fn();
    const { posts, user } = open(<AddTag onClose={vi.fn()} onAdded={onAdded} />, { categories: [{ id: hex(1), name: "Region" }, { id: hex(2), name: "Risk" }], refuseTag: 1 });
    const category = await screen.findByRole("combobox", { name: /Category/ });
    await user.type(screen.getByRole("textbox", { name: /Tag name/ }), "Low");
    await user.click(screen.getByRole("button", { name: "Create tag" }));
    expect(screen.getAllByText("Choose a category", { selector: ":not(option)" })).not.toHaveLength(0);
    await user.selectOptions(category, "New category");
    await user.type(screen.getByRole("textbox", { name: /New category name/ }), "Season");
    await user.click(screen.getByRole("button", { name: "Create tag" }));
    expect(await screen.findByText("That tag exists")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Create tag" }));
    await waitFor(() => expect(onAdded).toHaveBeenCalledTimes(1));
    expect(posts.filter((p) => p.path.endsWith("/tag-categories"))).toHaveLength(1);
  });

  it("lets the person try again when the categories do not load", async () => {
    const { user } = open(<AddTag initialName="High" onClose={vi.fn()} onAdded={vi.fn()} />, { categories: [{ id: hex(1), name: "Region" }], failLoads: 1 });
    await user.click(await screen.findByRole("button", { name: /retry|try again/i }));
    expect(((await screen.findByRole("combobox", { name: /Category/ })) as HTMLSelectElement).value).toBe(hex(1));
    expect(screen.getByDisplayValue("High")).toBeTruthy();
  });

  it("offers what was typed in a tag box, chooses the new tag and keeps the form", async () => {
    const onSave = vi.fn(async () => {});
    const { user } = open(<DepartmentFormDialog onClose={vi.fn()} onSave={onSave} />, { categories: [{ id: hex(1), name: "Region" }] });
    const form = await screen.findByRole("dialog");
    await user.type(within(form).getByRole("textbox", { name: /^Name/ }), "Kitchen");
    await user.type(within(form).getByRole("combobox", { name: /Tags/ }), "South");
    await user.click(within(form).getByRole("button", { name: 'Add tag "South"' }));
    const dialog = await screen.findByRole("dialog", { name: "Add tag" });
    await waitFor(() => expect((within(dialog).getByRole("combobox", { name: /Category/ }) as HTMLSelectElement).value).toBe(hex(1)));
    await user.click(within(dialog).getByRole("button", { name: "Create tag" }));
    expect(await within(form).findByRole("button", { name: "Remove Region: South" })).toBeTruthy();
    expect(onSave).not.toHaveBeenCalled();
    expect((within(form).getByRole("textbox", { name: /^Name/ }) as HTMLInputElement).value).toBe("Kitchen");
  });

  it("shows no button to someone who may not create tags", async () => {
    open(<DepartmentFormDialog onClose={vi.fn()} onSave={vi.fn()} />, { features: { "feat:departments": ["department:portal:create"] } });
    await screen.findByRole("dialog");
    expect(screen.queryByRole("button", { name: /Add tag/ })).toBeNull();
  });
});

it("adds a hierarchy node under a chosen parent, with a new type", async () => {
  const onAdded = vi.fn();
  const { posts, user } = open(<AddNode onClose={vi.fn()} onAdded={onAdded} />);
  // The loading dialog gives way to the form.
  await user.click(await screen.findByRole("button", { name: "Add type" }));
  const dialog = screen.getByRole("dialog", { name: "New hierarchy node" });
  const type = await screen.findByRole("dialog", { name: "Add hierarchy type" });
  await user.type(within(type).getByRole("textbox", { name: /Name/ }), "Region");
  await user.click(within(type).getByRole("button", { name: "Create type" }));
  await user.type(within(dialog).getByRole("textbox", { name: /^Name/ }), "North");
  await user.type(within(dialog).getByRole("textbox", { name: /^Code/ }), "N1");
  await user.click(within(dialog).getByRole("button", { name: "Create node" }));
  await waitFor(() => expect(onAdded).toHaveBeenCalled());
  expect(posts[1]!.body).toMatchObject({ parentId: ROOT.id, hierarchyTypeId: hex(901), name: "North" });
});
