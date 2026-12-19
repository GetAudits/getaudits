import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider, type ApiClient } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import type { HierarchyTypeOut, NodeOut, PersonNode } from "../src/api/generated/types.gen";
import { REQUIRED_FEATURES } from "../src/features";
import { HierarchyPage } from "../src/hierarchy/HierarchyPage";
import { problem, TAG_LABELS, type Call } from "./fakeAccess";

const T0 = "2026-12-01T09:00:00Z";
const hex = (n: number) => n.toString(16).padStart(32, "0");
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const TYPES: HierarchyTypeOut[] = [
  { id: hex(101), type: "ORGANISATION", name: "Organisation", isAnalyticsSpine: true, status: 1 },
  { id: hex(102), type: "REGION", name: "Region", isAnalyticsSpine: false, status: 1 },
];

function node(n: number, parent: NodeOut | null, over: Partial<NodeOut> = {}): NodeOut {
  return {
    id: hex(n),
    hierarchyTypeId: TYPES[parent ? 1 : 0]!.id,
    hierarchyType: parent ? "REGION" : "ORGANISATION",
    hierarchyTypeName: parent ? "Region" : "Organisation",
    parentId: parent?.id ?? null,
    name: `Node ${n}`,
    code: `N${n}`,
    path: parent ? `${parent.path}${hex(n)}/` : "/",
    tags: [],
    status: 1,
    childCount: 0,
    locationCount: 0,
    createdAt: T0,
    updatedAt: T0,
    ...over,
  };
}

function fakeHierarchy() {
  const root = node(1, null, { name: "Global Root", code: "GLOBAL", childCount: 2, locationCount: 3 });
  const north = node(2, root, { name: "North", childCount: 1 });
  const area = node(3, north, { name: "North Area", locationCount: 2 });
  const south = node(4, root, { name: "South" });
  const gone = node(5, root, { name: "Closed region", status: 2 });
  const nodes = [root, north, area, south, gone];
  const types = [...TYPES];
  const people: PersonNode[] = [
    { id: hex(201), name: "Boss Person", email: null, reportsToUserId: null, status: 1 } as PersonNode,
    { id: hex(202), name: "Team Member", email: null, reportsToUserId: hex(201), status: 1 } as PersonNode,
  ];
  const calls: Call[] = [];
  const failures: { method: string; prefix: string; response: () => Response }[] = [];
  function handle(method: string, path: string, query: URLSearchParams, body: Record<string, unknown>): Response {
    const failure = failures.findIndex((f) => f.method === method && path.startsWith(f.prefix));
    if (failure >= 0) return failures.splice(failure, 1)[0]!.response();
    const base = "/api/platform";
    if (method === "GET" && path === `${base}/tag-labels`) return json(200, TAG_LABELS);
    if (method === "GET" && path === `${base}/hierarchy-types`) return json(200, types);
    if (method === "POST" && path === `${base}/hierarchy-types`) {
      const made = { id: hex(150), type: "AREA", status: 1, ...body } as HierarchyTypeOut;
      types.push(made);
      return json(201, made);
    }
    if (method === "GET" && path === `${base}/hierarchy`) {
      const status = Number(query.get("status") ?? 1);
      return json(200, nodes.filter((n) => n.status === status));
    }
    if (method === "GET" && path === `${base}/users/people-tree`) return json(200, { items: people });
    if (method === "POST" && path === `${base}/hierarchy-nodes`) {
      const parent = nodes.find((n) => n.id === body.parentId)!;
      const made = node(60, parent, body as Partial<NodeOut>);
      nodes.push(made);
      return json(201, made);
    }
    const m = path.match(/^\/api\/platform\/hierarchy-nodes\/([0-9a-f]{32})(\/[a-z]+)?$/);
    if (m) {
      const found = nodes.find((n) => n.id === m[1])!;
      if (method === "PUT") return json(200, Object.assign(found, body));
      if (m[2] === "/move") return json(200, Object.assign(found, { parentId: body.parentId }));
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
  const platform = fakeHierarchy();
  const host = createFakeHost({ features, apiClient: platform.apiClient }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter>
      <HostProvider value={host}>
        <ToastProvider>
          <HierarchyPage />
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { platform, user, ...view };
}

const lastBody = (platform: ReturnType<typeof fakeHierarchy>, method: string, path: string) =>
  platform.calls.filter((c) => c.method === method && c.path === path).at(-1)?.body;

async function select(user: ReturnType<typeof userEvent.setup>, name: string) {
  const tree = await screen.findByRole("tree", { name: "Location hierarchy" });
  await user.click(within(tree).getByText(name));
  return screen.findByRole("region", { name });
}

describe("Location hierarchy", () => {
  it("shows the tree with counts and the selected node's details", async () => {
    const { user, container } = setup();
    const tree = await screen.findByRole("tree", { name: "Location hierarchy" });
    expect(within(tree).getByText("North")).toBeTruthy();
    expect(within(tree).queryByText("Closed region")).toBeNull();
    const details = await select(user, "North");
    expect(details.textContent).toContain("Region");
    expect(details.textContent).toContain("Global Root / North");
    expect(await axe(container)).toHaveNoViolations();
  });

  it("adds a child node under the selected node", async () => {
    const { platform, user } = setup();
    const details = await select(user, "North");
    await user.click(within(details).getByRole("button", { name: "Add child" }));
    const dialog = await screen.findByRole("dialog", { name: "New node under North" });
    await user.selectOptions(within(dialog).getByLabelText(/Type/), "Region");
    await user.type(within(dialog).getByLabelText(/Name/), "North East");
    await user.type(within(dialog).getByLabelText(/Code/), "NE");
    await user.click(within(dialog).getByRole("button", { name: "Create node" }));
    await waitFor(() =>
      expect(lastBody(platform, "POST", "/api/platform/hierarchy-nodes")).toEqual({
        hierarchyTypeId: hex(102),
        parentId: hex(2),
        name: "North East",
        code: "NE",
        tags: [],
      }),
    );
  });

  it("moves a node, never under its own subtree", async () => {
    const { platform, user } = setup();
    const details = await select(user, "North");
    await user.click(within(details).getByRole("button", { name: "Move" }));
    const dialog = await screen.findByRole("dialog", { name: "Move North" });
    const parent = within(dialog).getByLabelText(/New parent/) as HTMLSelectElement;
    const labels = Array.from(parent.options).map((o) => o.textContent ?? "");
    expect(labels.some((l) => l.includes("North Area"))).toBe(false);
    await user.selectOptions(parent, hex(4));
    await user.click(within(dialog).getByRole("button", { name: "Move node" }));
    await waitFor(() =>
      expect(lastBody(platform, "POST", `/api/platform/hierarchy-nodes/${hex(2)}/move`)).toEqual({ parentId: hex(4) }),
    );
  });

  it("explains why a node holding locations cannot be archived", async () => {
    const { platform, user } = setup();
    platform.failNext("POST", `/api/platform/hierarchy-nodes/${hex(3)}/archive`, () =>
      problem(409, "node_has_locations", "Move this node's locations to another node before archiving it"),
    );
    await select(user, "North");
    const details = await select(user, "North Area");
    await user.click(within(details).getByRole("button", { name: "Archive" }));
    const confirm = await screen.findByRole("dialog", { name: "Archive node?" });
    await user.click(within(confirm).getByRole("button", { name: "Archive" }));
    expect(await screen.findByText("Move this node's locations to another node before archiving it")).toBeTruthy();
  });

  it("lists archived nodes and restores one", async () => {
    const { platform, user } = setup();
    await user.click(await screen.findByRole("checkbox", { name: "Show archived" }));
    await user.click(await screen.findByRole("button", { name: "Restore Closed region" }));
    await waitFor(() =>
      expect(platform.calls.some((c) => c.method === "POST" && c.path === `/api/platform/hierarchy-nodes/${hex(5)}/restore`)).toBe(true),
    );
  });

  it("adds a hierarchy type and marks it as the analytics spine", async () => {
    const { platform, user } = setup();
    await user.click(await screen.findByRole("button", { name: "Hierarchy types" }));
    const dialog = await screen.findByRole("dialog", { name: "Hierarchy types" });
    expect(within(dialog).getByText("Organisation").closest("li")!.textContent).toContain("Analytics spine");
    await user.type(within(dialog).getByLabelText(/New type name/), "Area");
    await user.click(within(dialog).getByRole("checkbox", { name: "Make it the analytics spine" }));
    await user.click(within(dialog).getByRole("button", { name: "Add type" }));
    await waitFor(() =>
      expect(lastBody(platform, "POST", "/api/platform/hierarchy-types")).toEqual({ name: "Area", isAnalyticsSpine: true }),
    );
  });

  it("shows the people hierarchy as a read-only tree", async () => {
    const { user } = setup();
    await user.click(await screen.findByRole("tab", { name: "People" }));
    const tree = await screen.findByRole("tree", { name: "People hierarchy" });
    const boss = within(tree).getByText("Boss Person").closest("li")!;
    expect(boss.getAttribute("aria-level")).toBe("1");
    const member = within(tree).getByText("Team Member").closest("li")!;
    expect(member.getAttribute("aria-level")).toBe("2");
  });

  it("offers no changes to a view-only user", async () => {
    const { user } = setup({ ...REQUIRED_FEATURES, "feat:hierarchy_nodes": ["hierarchy_node:portal:view"] });
    const details = await select(user, "North");
    expect(within(details).queryByRole("button", { name: "Add child" })).toBeNull();
    expect(within(details).queryByRole("button", { name: "Move" })).toBeNull();
    expect(screen.queryByRole("button", { name: "New type" })).toBeNull();
  });
});
