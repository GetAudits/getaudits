import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider, type ApiClient } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import type { ComponentType } from "react";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import type { GroupAuditOut, PersonSeenOut } from "../src/api/audits/generated/types.gen";
import { REQUIRED_FEATURES } from "../src/features";
import { GroupAuditsPage } from "../src/people/GroupAuditsPage";
import { PeopleSeenPage } from "../src/people/PeopleSeenPage";
import { LOCATIONS, problem, type Call } from "./fakeAccess";
import { createFakeChecklists, makeChecklist } from "./fakeChecklists";

const T0 = "2026-12-01T09:00:00Z";
const hex = (n: number) => n.toString(16).padStart(32, "0");
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const page = (items: unknown[]) => json(200, { items, total: items.length, page: 1, size: 25 });

function person(n: number, over: Partial<PersonSeenOut> = {}): PersonSeenOut {
  return { id: hex(n), name: `Person ${n}`, reference: "", role: "", locationIds: [], archived: false, updatedAt: T0, ...over };
}

const CHECKLISTS = [
  makeChecklist(1, { name: "Opening checks" }),
  makeChecklist(2, { name: "Closing checks" }),
  makeChecklist(3, { name: "Fire safety" }),
  makeChecklist(4, { name: "Draft only", publishedVersion: null, inUse: false }),
];

function group(n: number, over: Partial<GroupAuditOut> = {}): GroupAuditOut {
  return {
    id: hex(n),
    name: `Group ${n}`,
    checklists: [
      { id: CHECKLISTS[0]!.id, name: "Opening checks", available: true, personSeen: "off" },
      { id: CHECKLISTS[1]!.id, name: "Closing checks", available: false, personSeen: "off" },
    ],
    locationIds: [],
    archived: false,
    updatedAt: T0,
    ...over,
  };
}

/** A fake audits service for people seen and group audits, with forms and platform lookups. */
function fakeAudits() {
  const people = [
    person(1, { name: "Ana Diaz", reference: "S-1", role: "Chef", locationIds: [LOCATIONS[0]!.id] }),
    person(2, { name: "Ben Ross" }),
    person(3, { name: "Old Hand", archived: true }),
  ];
  const groups = [group(10, { name: "Morning round" }), group(11, { name: "Retired round", archived: true })];
  const checklists = createFakeChecklists(CHECKLISTS);
  const calls: Call[] = [];
  const failures: { method: string; prefix: string; response: () => Response }[] = [];
  let next = 50;
  function handle(method: string, path: string, query: URLSearchParams, body: Record<string, unknown>): Response {
    const failure = failures.findIndex((f) => f.method === method && path.startsWith(f.prefix));
    if (failure >= 0) return failures.splice(failure, 1)[0]!.response();
    if (path.startsWith("/api/forms/")) return checklists.handle(method, path, query, body)!;
    if (method === "GET" && path === "/api/platform/locations") return page(LOCATIONS);
    const location = path.match(/^\/api\/platform\/locations\/([0-9a-f]{32})$/);
    if (method === "GET" && location) return json(200, LOCATIONS.find((l) => l.id === location[1]));
    for (const [base, rows, make] of [
      ["/api/audits/people-seen", people, (b: Record<string, unknown>) => person(next++, b as Partial<PersonSeenOut>)],
      [
        "/api/audits/group-audits",
        groups,
        (b: Record<string, unknown>) =>
          group(next++, {
            name: String(b.name),
            locationIds: (b.locationIds as string[]) ?? [],
            checklists: (b.checklistIds as string[]).map((id) => ({
              id,
              name: CHECKLISTS.find((c) => c.id === id)!.name,
              available: true,
              personSeen: "off" as const,
            })),
          }),
      ],
    ] as const) {
      const list = rows as { id: string; name: string; archived: boolean }[];
      if (method === "GET" && path === base) {
        const archived = query.get("status") === "archived";
        const search = (query.get("search") ?? "").toLowerCase();
        return page(list.filter((r) => r.archived === archived && r.name.toLowerCase().includes(search)));
      }
      if (method === "POST" && path === base) {
        const made = make(body);
        list.push(made);
        return json(201, made);
      }
      const m = path.startsWith(`${base}/`) ? path.slice(base.length + 1).match(/^([0-9a-f]{32})(\/[a-z]+)?$/) : null;
      if (m) {
        const found = list.find((r) => r.id === m[1])!;
        if (method === "PUT") return json(200, Object.assign(found, body));
        if (m[2] === "/archive") return json(200, Object.assign(found, { archived: true }));
        if (m[2] === "/restore") return json(200, Object.assign(found, { archived: false }));
      }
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

function setup(Page: ComponentType, features: Record<string, string[]> = REQUIRED_FEATURES) {
  const audits = fakeAudits();
  const host = createFakeHost({ features, apiClient: audits.apiClient }).host();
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
  return { audits, user, ...view };
}

const lastBody = (audits: ReturnType<typeof fakeAudits>, method: string, path: string) =>
  audits.calls.filter((c) => c.method === method && c.path === path).at(-1)?.body;

describe("People seen (FR-009-25)", () => {
  it("lists people with reference, role and locations, filters, and passes the accessibility check", async () => {
    const { audits, user, container } = setup(PeopleSeenPage);
    const table = await screen.findByRole("table", { name: "People seen" });
    const ana = (await within(table).findByText("Ana Diaz")).closest("tr")!;
    expect(ana.textContent).toContain("S-1");
    expect(ana.textContent).toContain("Chef");
    expect(ana.textContent).toContain("1 location");
    expect(within(table).getByText("Ben Ross").closest("tr")!.textContent).toContain("All locations");
    expect(within(table).queryByText("Old Hand")).toBeNull();
    expect(await axe(container)).toHaveNoViolations();

    await user.type(screen.getByRole("searchbox", { name: "Search people" }), "ben");
    await waitFor(() => expect(audits.calls.at(-1)?.query.get("search")).toBe("ben"));
    await user.click(screen.getByRole("button", { name: "Archived" }));
    await waitFor(() => expect(audits.calls.at(-1)?.query.get("status")).toBe("archived"));
  });

  it("adds a person at specific locations and asks for a name first", async () => {
    const { audits, user } = setup(PeopleSeenPage);
    await screen.findByText("Ana Diaz");
    await user.click(screen.getByRole("button", { name: "Add person" }));
    const dialog = await screen.findByRole("dialog", { name: "Add person seen" });
    await user.click(within(dialog).getByRole("button", { name: "Add person" }));
    expect(await within(dialog).findByText("Enter a name")).toBeTruthy();
    expect(await axe(dialog)).toHaveNoViolations();

    await user.type(within(dialog).getByRole("textbox", { name: /Name/ }), "  Cara Lee ");
    await user.type(within(dialog).getByRole("textbox", { name: /Reference/ }), "R-9");
    await user.type(within(dialog).getByRole("textbox", { name: /Role/ }), "Resident");
    await user.click(within(dialog).getByRole("radio", { name: "Specific locations" }));
    await user.click(await within(dialog).findByRole("checkbox", { name: "Harbour Store" }));
    await user.click(within(dialog).getByRole("button", { name: "Add person" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(lastBody(audits, "POST", "/api/audits/people-seen")).toEqual({
      name: "Cara Lee",
      reference: "R-9",
      role: "Resident",
      locationIds: [LOCATIONS[1]!.id],
    });
    expect(await screen.findByText("Person added")).toBeTruthy();
  });

  it("edits, archives after confirming, and restores", async () => {
    const { audits, user } = setup(PeopleSeenPage);
    await screen.findByText("Ben Ross");
    await user.click(await screen.findByRole("button", { name: "Actions for Ben Ross" }));
    await user.click(screen.getByRole("button", { name: "Edit Ben Ross" }));
    const dialog = await screen.findByRole("dialog", { name: "Edit Ben Ross" });
    await user.type(within(dialog).getByRole("textbox", { name: /Role/ }), "Porter");
    await user.click(within(dialog).getByRole("button", { name: "Save changes" }));
    await waitFor(() => expect(lastBody(audits, "PUT", `/api/audits/people-seen/${hex(2)}`)).toMatchObject({ role: "Porter" }));

    await user.click(await screen.findByRole("button", { name: "Actions for Ben Ross" }));
    await user.click(await screen.findByRole("button", { name: "Archive Ben Ross" }));
    const confirm = await screen.findByRole("dialog", { name: "Archive person?" });
    await user.click(within(confirm).getByRole("button", { name: "Archive" }));
    await waitFor(() =>
      expect(audits.calls.some((c) => c.method === "POST" && c.path === `/api/audits/people-seen/${hex(2)}/archive`)).toBe(true),
    );
    await user.click(screen.getByRole("button", { name: "Archived" }));
    await user.click(await screen.findByRole("button", { name: "Restore Old Hand" }));
    await waitFor(() =>
      expect(audits.calls.some((c) => c.path === `/api/audits/people-seen/${hex(3)}/restore`)).toBe(true),
    );
  });

  it("offers no changes to a user who can only view", async () => {
    setup(PeopleSeenPage, { "feat:people_seen": ["person_seen:portal:view"] });
    await screen.findByText("Ana Diaz");
    expect(screen.queryByRole("button", { name: "Add person" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Edit Ana Diaz" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Archive Ana Diaz" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Actions for Ana Diaz" })).toBeNull();
  });
});

describe("Group audits (FR-009-27)", () => {
  it("lists groups with their checklists in order and marks one no longer available", async () => {
    const { container } = setup(GroupAuditsPage);
    const table = await screen.findByRole("table", { name: "Group audits" });
    const row = (await within(table).findByText("Morning round")).closest("tr")!;
    expect(row.textContent).toContain("Opening checks, Closing checks (not available)");
    expect(row.textContent).toContain("All locations");
    expect(within(table).queryByText("Retired round")).toBeNull();
    expect(await axe(container)).toHaveNoViolations();
  });

  it("creates a group of published checklists in the chosen order", async () => {
    const { audits, user } = setup(GroupAuditsPage);
    await screen.findByText("Morning round");
    await user.click(screen.getByRole("button", { name: "Add group audit" }));
    const dialog = await screen.findByRole("dialog", { name: "Add group audit" });
    await within(dialog).findByRole("button", { name: "Add Opening checks" });
    // Only published checklists that are available for audits are offered.
    expect(within(dialog).queryByRole("button", { name: "Add Draft only" })).toBeNull();

    await user.type(within(dialog).getByRole("textbox", { name: /Name/ }), "Evening round");
    await user.click(within(dialog).getByRole("button", { name: "Add Fire safety" }));
    await user.click(within(dialog).getByRole("button", { name: "Create group audit" }));
    expect(await within(dialog).findByText("Add at least 2 checklists")).toBeTruthy();
    expect(lastBody(audits, "POST", "/api/audits/group-audits")).toBeUndefined();

    await user.click(within(dialog).getByRole("button", { name: "Add Closing checks" }));
    await user.click(within(dialog).getByRole("button", { name: "Move Closing checks up" }));
    expect(await axe(dialog)).toHaveNoViolations();
    await user.click(within(dialog).getByRole("button", { name: "Create group audit" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(lastBody(audits, "POST", "/api/audits/group-audits")).toEqual({
      name: "Evening round",
      checklistIds: [CHECKLISTS[1]!.id, CHECKLISTS[2]!.id],
      locationIds: [],
    });
    expect(await screen.findByText("Group audit created")).toBeTruthy();
  });

  it("keeps focus in the checklist list after Add and Remove (CodeAnt on #419)", async () => {
    const { user } = setup(GroupAuditsPage);
    await screen.findByText("Morning round");
    await user.click(screen.getByRole("button", { name: "Add group audit" }));
    const dialog = await screen.findByRole("dialog", { name: "Add group audit" });
    await user.click(await within(dialog).findByRole("button", { name: "Add Opening checks" }));
    await waitFor(() => expect(document.activeElement?.getAttribute("aria-label")).toMatch(/^Add /));
    await user.click(within(dialog).getByRole("button", { name: "Add Fire safety" }));
    await user.click(within(dialog).getByRole("button", { name: "Remove Opening checks" }));
    await waitFor(() => expect(document.activeElement?.getAttribute("aria-label")).toBe("Remove Fire safety"));
    await user.click(within(dialog).getByRole("button", { name: "Remove Fire safety" }));
    await waitFor(() => expect(document.activeElement).toBe(within(dialog).getByRole("searchbox", { name: "Search published checklists" })));
  });

  it("shows a taken name and a checklist the server refuses on the right field", async () => {
    const { audits, user } = setup(GroupAuditsPage);
    await screen.findByText("Morning round");
    await user.click(await screen.findByRole("button", { name: "Actions for Morning round" }));
    await user.click(screen.getByRole("button", { name: "Edit Morning round" }));
    const dialog = await screen.findByRole("dialog", { name: "Edit Morning round" });
    expect(within(dialog).getByText(/Closing checks \(no longer available for audits\)/)).toBeTruthy();

    audits.failNext("PUT", "/api/audits/group-audits/", () =>
      problem(409, "name_taken", "A group audit with this name already exists", { field: "name" }),
    );
    await user.click(within(dialog).getByRole("button", { name: "Save changes" }));
    expect(await within(dialog).findByText("A group audit with this name already exists")).toBeTruthy();

    audits.failNext("PUT", "/api/audits/group-audits/", () =>
      problem(422, "checklist_not_available", "Every checklist in a group must be published and available for audits", {
        field: "checklistIds",
      }),
    );
    await user.click(within(dialog).getByRole("button", { name: "Save changes" }));
    expect(await within(dialog).findByRole("alert")).toBeTruthy();
    expect(within(dialog).getByRole("alert").textContent).toContain("must be published");

    await user.click(within(dialog).getByRole("button", { name: "Remove Closing checks" }));
    await user.click(within(dialog).getByRole("button", { name: "Add Fire safety" }));
    await user.click(within(dialog).getByRole("button", { name: "Save changes" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(lastBody(audits, "PUT", `/api/audits/group-audits/${hex(10)}`)).toMatchObject({
      checklistIds: [CHECKLISTS[0]!.id, CHECKLISTS[2]!.id],
    });
  });

  it("archives a group after confirming and restores an archived one", async () => {
    const { audits, user } = setup(GroupAuditsPage);
    await user.click(await screen.findByRole("button", { name: "Actions for Morning round" }));
    await user.click(await screen.findByRole("button", { name: "Archive Morning round" }));
    const confirm = await screen.findByRole("dialog", { name: "Archive group audit?" });
    expect(confirm.textContent).toContain("can no longer be started");
    await user.click(within(confirm).getByRole("button", { name: "Archive" }));
    await waitFor(() => expect(audits.calls.some((c) => c.path === `/api/audits/group-audits/${hex(10)}/archive`)).toBe(true));
    await user.click(screen.getByRole("button", { name: "Archived" }));
    await user.click(await screen.findByRole("button", { name: "Restore Retired round" }));
    await waitFor(() => expect(audits.calls.some((c) => c.path === `/api/audits/group-audits/${hex(11)}/restore`)).toBe(true));
  });
});
