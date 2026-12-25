import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider, type ApiClient } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import type { CategoryOut, TagOut } from "../src/api/generated/types.gen";
import { REQUIRED_FEATURES } from "../src/features";
import { TagsPage } from "../src/tags/TagsPage";
import { problem, type Call } from "./fakeAccess";
import { createFakeChecklists, makeChecklist } from "./fakeChecklists";

const T0 = "2026-12-01T09:00:00Z";
const hex = (n: number) => n.toString(16).padStart(32, "0");
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

function tag(n: number, category: CategoryOut, name: string, usage = { locations: 0, users: 0, departments: 0 }): TagOut {
  const label = category.name === "Uncategorised" ? name : `${category.name}: ${name}`;
  return { id: hex(n), categoryId: category.id, name, label, status: 1, usage, createdAt: T0, updatedAt: T0 };
}

function catalogue(): CategoryOut[] {
  const region: CategoryOut = { id: hex(1), name: "Region", isSystem: false, status: 1, tags: [], createdAt: T0, updatedAt: T0 };
  const other: CategoryOut = { id: hex(2), name: "Uncategorised", isSystem: true, status: 1, tags: [], createdAt: T0, updatedAt: T0 };
  region.tags = [tag(11, region, "North", { locations: 3, users: 1, departments: 0 })];
  other.tags = [tag(21, other, "night")];
  return [region, other];
}

function fakeTags() {
  const cats = catalogue();
  const checklists = createFakeChecklists([
    makeChecklist(1, { name: "Opening checks", tagIds: [hex(11)] }),
    makeChecklist(2, { name: "Closing checks", tagIds: [hex(11)] }),
    makeChecklist(3, { name: "Fire safety" }),
  ]);
  const calls: Call[] = [];
  const failures: { method: string; prefix: string; response: () => Response }[] = [];
  let next = 50;
  const allTags = () => cats.flatMap((c) => c.tags);
  function handle(method: string, path: string, query: URLSearchParams, body: Record<string, string>): Response {
    const failure = failures.findIndex((f) => f.method === method && path.startsWith(f.prefix));
    if (failure >= 0) return failures.splice(failure, 1)[0]!.response();
    if (path.startsWith("/api/forms/")) return checklists.handle(method, path, query, body)!;
    const base = "/api/platform";
    if (method === "GET" && path === `${base}/tag-categories`) {
      const archived = query.get("include_archived") === "true";
      return json(
        200,
        cats
          .filter((c) => archived || c.status === 1)
          .map((c) => ({ ...c, tags: c.tags.filter((t) => archived || t.status === 1) })),
      );
    }
    if (method === "POST" && path === `${base}/tag-categories`) {
      const cat: CategoryOut = { id: hex(next++), name: body.name!, isSystem: false, status: 1, tags: [], createdAt: T0, updatedAt: T0 };
      cats.push(cat);
      return json(201, cat);
    }
    if (method === "POST" && path === `${base}/tags`) {
      const cat = cats.find((c) => c.id === body.categoryId)!;
      const made = tag(next++, cat, body.name!);
      cat.tags.push(made);
      return json(201, made);
    }
    const t = path.match(/^\/api\/platform\/tags\/([0-9a-f]{32})(\/[a-z]+)?$/);
    if (t) {
      const found = allTags().find((x) => x.id === t[1])!;
      const cat = cats.find((c) => c.id === found.categoryId)!;
      if (method === "PUT") {
        found.name = body.name!;
        found.label = cat.isSystem ? found.name : `${cat.name}: ${found.name}`;
        return json(200, found);
      }
      if (t[2] === "/archive") return json(200, Object.assign(found, { status: 2 }));
      if (t[2] === "/restore") return json(200, Object.assign(found, { status: 1 }));
      if (t[2] === "/usage") {
        return json(200, {
          locations: [{ id: hex(101), name: "Site One" }],
          users: [{ id: hex(102), name: "Pat Doe" }],
          departments: [],
        });
      }
    }
    const c = path.match(/^\/api\/platform\/tag-categories\/([0-9a-f]{32})(\/[a-z]+)?$/);
    if (c) {
      const found = cats.find((x) => x.id === c[1])!;
      if (method === "PUT") return json(200, Object.assign(found, { name: body.name }));
      if (c[2] === "/archive") return json(200, Object.assign(found, { status: 2 }));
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
  const platform = fakeTags();
  const host = createFakeHost({ features, apiClient: platform.apiClient }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter>
      <HostProvider value={host}>
        <ToastProvider>
          <TagsPage />
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { platform, user, ...view };
}

const sent = (platform: ReturnType<typeof fakeTags>, method: string, path: string) =>
  platform.calls.filter((c) => c.method === method && c.path === path).at(-1)?.body as Record<string, unknown>;

describe("Tags", () => {
  it("shows categories with their tags and usage counts", async () => {
    const { container } = setup();
    const region = await screen.findByRole("region", { name: "Region" });
    expect(within(region).getByText("North")).toBeTruthy();
    expect(within(region).getByRole("button", { name: /^Tag North, used \d+ times$/ })).toBeTruthy();
    const other = screen.getByRole("region", { name: "Uncategorised" });
    expect(within(other).queryByRole("button", { name: "Rename category Uncategorised" })).toBeNull();
    expect(await axe(container)).toHaveNoViolations();
  });

  it("adds a category and a tag", async () => {
    const { platform, user } = setup();
    await user.click(await screen.findByRole("button", { name: "New category" }));
    let dialog = await screen.findByRole("dialog", { name: "New category" });
    await user.type(within(dialog).getByLabelText(/Name/), "Shift");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(sent(platform, "POST", "/api/platform/tag-categories")).toEqual({ name: "Shift" }));
    const card = await screen.findByRole("region", { name: "Shift" });
    await user.click(within(card).getByRole("button", { name: "Add tag to Shift" }));
    dialog = await screen.findByRole("dialog", { name: "Add tag to Shift" });
    await user.type(within(dialog).getByLabelText(/Name/), "Night");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(sent(platform, "POST", "/api/platform/tags")).toMatchObject({ name: "Night" }));
    expect(await within(await screen.findByRole("region", { name: "Shift" })).findByText("Night")).toBeTruthy();
  });

  it("renames a tag, telling the admin every record follows", async () => {
    const { platform, user } = setup();
    await user.click(await screen.findByRole("button", { name: /^Tag North, used/ }));
    await user.click(await screen.findByRole("button", { name: "Rename tag North" }));
    const dialog = await screen.findByRole("dialog", { name: "Rename tag North" });
    expect(dialog.textContent).toContain("every record");
    const field = within(dialog).getByLabelText(/Name/);
    await user.clear(field);
    await user.type(field, "Northern");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(sent(platform, "PUT", `/api/platform/tags/${hex(11)}`)).toEqual({ name: "Northern" }));
    expect(await screen.findByText("Northern")).toBeTruthy();
  });

  it("shows a duplicate name on the field", async () => {
    const { platform, user } = setup();
    platform.failNext("POST", "/api/platform/tag-categories", () =>
      problem(409, "duplicate_name", "A tag or category with this name already exists here"),
    );
    await user.click(await screen.findByRole("button", { name: "New category" }));
    const dialog = await screen.findByRole("dialog", { name: "New category" });
    await user.type(within(dialog).getByLabelText(/Name/), "Region");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await within(dialog).findByText(/already exists/)).toBeTruthy();
  });

  it("archives a tag only after confirming, and restores it from the archived view", async () => {
    const { platform, user } = setup();
    await user.click(await screen.findByRole("button", { name: /^Tag North, used/ }));
    await user.click(await screen.findByRole("button", { name: "Archive tag North" }));
    const confirm = await screen.findByRole("dialog", { name: "Archive tag?" });
    expect(confirm.textContent).toContain("keep it");
    await user.click(within(confirm).getByRole("button", { name: "Archive" }));
    await waitFor(() =>
      expect(platform.calls.some((c) => c.path === `/api/platform/tags/${hex(11)}/archive`)).toBe(true),
    );
    await waitFor(() => expect(screen.queryByText("North")).toBeNull());
    await user.click(screen.getByRole("button", { name: "With archived" }));
    await user.click(await screen.findByRole("button", { name: /^Tag North, used .*archived$/i }));
    await user.click(await screen.findByRole("button", { name: "Restore tag North" }));
    await waitFor(() =>
      expect(platform.calls.some((c) => c.path === `/api/platform/tags/${hex(11)}/restore`)).toBe(true),
    );
  });

  it("counts the checklists carrying a tag and lists them (FR-002-35)", async () => {
    const { user } = setup({ ...REQUIRED_FEATURES, "feat:checklists": ["checklist:portal:view"] });
    await user.click(await screen.findByRole("button", { name: /^Tag North, used \d+ times$/ }));
    const dialog = await screen.findByRole("dialog", { name: "Where Region: North is used" });
    const list = await within(dialog).findByRole("region", { name: "Checklists" });
    expect(within(list).getByText("Opening checks")).toBeTruthy();
    expect(within(list).getByText("Closing checks")).toBeTruthy();
    expect(within(list).queryByText("Fire safety")).toBeNull();
  });

  it("shows no checklist counts to an admin without checklist access", async () => {
    setup();
    await screen.findByRole("button", { name: /^Tag North, used \d+ times$/ });
    expect(within(screen.getByRole("region", { name: "Region" })).getByText(/^Used on/).textContent).not.toContain("checklists");
  });

  it("opens where a tag is applied from its count", async () => {
    const { user } = setup();
    await user.click(await screen.findByRole("button", { name: /^Tag North, used \d+ times$/ }));
    const dialog = await screen.findByRole("dialog", { name: "Where Region: North is used" });
    expect(await within(dialog).findByText("Site One")).toBeTruthy();
    expect(within(dialog).getByText("Pat Doe")).toBeTruthy();
  });

  it("offers no changes to a view-only admin", async () => {
    const { user } = setup({ "feat:tags": ["tag:portal:view"] });
    await user.click(await screen.findByRole("button", { name: /^Tag North, used/ }));
    await screen.findByRole("dialog", { name: "Where Region: North is used" });
    expect(screen.queryByRole("button", { name: "New category" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Rename tag North" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Archive tag North" })).toBeNull();
  });
});
