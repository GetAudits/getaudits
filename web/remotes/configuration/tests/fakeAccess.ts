import type { ApiClient } from "@getaudits/host-contract";
import type { PolicyOut, RoleOut } from "../src/api/generated/types.gen";
import { createFakeChecklists } from "./fakeChecklists";

export type Call = { method: string; path: string; query: URLSearchParams; body: unknown };

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

export const problem = (status: number, code: string, message: string, details: unknown = null) =>
  json(status, { error: { code, message, details, requestId: "req-test" } });

const hex = (n: number) => n.toString(16).padStart(32, "0");
const T0 = "2026-12-01T09:00:00Z";
const LEVELS = ["off", "read", "edit", "full"];
const VERBS: Record<string, string[]> = {
  off: [],
  read: ["view"],
  edit: ["view", "create", "edit"],
  full: ["view", "create", "edit", "archive"],
};

function row(feature: string, entity: string, label: string, comingSoon = false) {
  return {
    feature,
    label,
    group: comingSoon ? "audits" : "configuration",
    ceiling: { FULL: "full", LITE: "off", GUEST: "off" },
    comingSoon,
    actionsByLevel: Object.fromEntries(LEVELS.map((l) => [l, VERBS[l]!.map((v) => `${entity}:portal:${v}`)])),
  };
}

/** Labels the tag pickers offer (GET /tag-labels). */
export const TAG_LABELS = ["kitchen", "night", "north", "Region: North"];

/** A row with extra capabilities (004 FR-004-28): Lite may read and hold skip and others. */
const schedules = {
  ...row("feat:schedules", "schedule", "Schedules"),
  group: "audits",
  ceiling: { FULL: "full", LITE: "read", GUEST: "read" },
  extras: [
    { name: "skip", action: "schedule:portal:skip", tiers: ["FULL", "LITE"] },
    { name: "lock", action: "schedule:portal:lock", tiers: ["FULL"] },
    { name: "reassign", action: "schedule:portal:reassign", tiers: ["FULL"] },
    { name: "others", action: "schedule:portal:others", tiers: ["FULL", "LITE"] },
  ],
};

export const CATALOGUE = {
  levels: LEVELS,
  rows: [
    row("feat:companies", "company", "Companies"),
    row("feat:locations", "location", "Locations"),
    row("feat:users", "user", "Users"),
    row("feat:checklists", "checklist", "Checklists", true),
    schedules,
  ],
};

const place = (n: number, name: string) => ({
  id: hex(n),
  companyId: hex(1),
  name,
  code: `L${n}`,
  tags: [],
  street: null,
  city: null,
  state: null,
  postcode: null,
  country: null,
  latitude: null,
  longitude: null,
  timeZone: "UTC",
  hierarchyNodeId: null,
  status: 1,
  createdAt: T0,
  updatedAt: T0,
});
/** Locations and hierarchy nodes the data access pickers offer. */
export const LOCATIONS = [place(301, "Bakery Street"), place(302, "Harbour Store")];
export const NODES = [
  { id: hex(401), hierarchyTypeId: hex(400), hierarchyType: "ORGANISATION", parentId: null, name: "Global Root", code: "GLOBAL", path: "/", tags: [], status: 1 },
  { id: hex(402), hierarchyTypeId: hex(400), hierarchyType: "REGION", parentId: hex(401), name: "North", code: "N", path: `/${hex(402)}/`, tags: [], status: 1 },
];

export function makePolicy(n: number, overrides: Partial<PolicyOut> = {}): PolicyOut {
  return {
    id: hex(800 + n),
    name: `Set ${n}`,
    description: null,
    licenceType: "FULL",
    isSystem: false,
    status: 1,
    levels: { "feat:companies": "read", "feat:locations": "off", "feat:users": "off", "feat:checklists": "off" },
    companyIds: [],
    locationIds: [],
    locationTags: [],
    hierarchyNodeIds: [],
    departmentIds: [],
    checklistIds: [],
    checklistTagIds: [],
    roleCount: 0,
    userCount: 0,
    createdAt: T0,
    updatedAt: T0,
    ...overrides,
  };
}

export function makeRole(n: number, overrides: Partial<RoleOut> = {}): RoleOut {
  return {
    id: hex(900 + n),
    name: `Role ${n}`,
    description: null,
    licenceType: "LITE",
    isSystem: false,
    status: 1,
    policies: [{ id: hex(801), name: "Set 1", licenceType: "LITE" }],
    userCount: 1,
    createdAt: T0,
    updatedAt: T0,
    ...overrides,
  };
}

export type FakeAccess = {
  apiClient: ApiClient;
  calls: Call[];
  failNext: (method: string, prefix: string, response: () => Response) => void;
};

/** In-memory stand-in for roles, permission sets, the catalogue, companies and preview. */
export function createFakeAccess(roles: RoleOut[], policies: PolicyOut[]): FakeAccess {
  const checklists = createFakeChecklists();
  const calls: Call[] = [];
  const failures: { method: string; prefix: string; response: () => Response }[] = [];
  let next = 50;
  const page = (items: unknown[]) => json(200, { items, total: items.length, totalPages: 1, page: 1, size: 25 });

  function handle(method: string, path: string, query: URLSearchParams, body: unknown): Response {
    const failure = failures.findIndex((f) => f.method === method && path.startsWith(f.prefix));
    if (failure >= 0) return failures.splice(failure, 1)[0]!.response();
    const base = "/api/platform";
    const forms = checklists.handle(method, path, query, body);
    if (forms) return forms;
    if (method === "GET" && path === "/api/platform/tag-labels") return json(200, TAG_LABELS);
    if (method === "GET" && path === `${base}/permission-catalogue`) return json(200, CATALOGUE);
    if (method === "GET" && path === `${base}/departments`) {
      // The list endpoint returns active departments only unless status=2 is asked for.
      const all = [
        { id: "0".repeat(29) + "d01", name: "Bakery", icon: "store", tags: [], status: 1, createdAt: T0, updatedAt: T0 },
        { id: "0".repeat(29) + "d02", name: "Closed site", icon: "store", tags: [], status: 2, createdAt: T0, updatedAt: T0 },
      ];
      return page(all.filter((d) => d.status === Number(query.get("status") ?? 1)));
    }
    if (method === "GET" && path === `${base}/companies`) {
      return page([
        { id: hex(1), name: "Company One", code: "C1", description: null, status: 1, createdAt: T0, updatedAt: T0 },
        { id: hex(2), name: "Company Two", code: "C2", description: null, status: 1, createdAt: T0, updatedAt: T0 },
      ]);
    }
    if (method === "GET" && path === `${base}/locations`) {
      const search = (query.get("search") ?? "").toLowerCase();
      return page(LOCATIONS.filter((l) => l.name.toLowerCase().includes(search)));
    }
    const location = path.match(/^\/api\/platform\/locations\/([0-9a-f]{32})$/);
    if (method === "GET" && location) {
      const found = LOCATIONS.find((l) => l.id === location[1]);
      return found ? json(200, found) : problem(404, "not_found", "Location not found");
    }
    if (method === "GET" && path === `${base}/hierarchy-nodes`) return json(200, NODES);
    if (method === "GET" && path === `${base}/roles`) {
      const status = Number(query.get("status") ?? 1);
      const licence = query.get("licence");
      const text = (query.get("search") ?? "").toLowerCase();
      return page(
        roles.filter(
          (r) => r.status === status && (!licence || r.licenceType === licence) && r.name.toLowerCase().includes(text),
        ),
      );
    }
    if (method === "GET" && path === `${base}/policies`) {
      const status = Number(query.get("status") ?? 1);
      return page(policies.filter((p) => p.status === status));
    }
    if (method === "POST" && path === `${base}/roles`) {
      const role = makeRole(next++, { ...(body as object), userCount: 0 } as Partial<RoleOut>);
      roles.push(role);
      return json(201, role);
    }
    if (method === "POST" && path === `${base}/policies`) {
      const policy = makePolicy(next++, body as Partial<PolicyOut>);
      policies.push(policy);
      return json(201, policy);
    }
    const role = path.match(/^\/api\/platform\/roles\/([0-9a-f]{32})(\/[a-z]+)?$/);
    if (role) {
      const found = roles.find((r) => r.id === role[1]);
      if (!found) return problem(404, "not_found", "Role not found");
      if (method === "PUT") {
        Object.assign(found, body as object);
        return json(200, found);
      }
      if (role[2] === "/archive") return json(200, Object.assign(found, { status: 2 }));
      if (role[2] === "/restore") return json(200, Object.assign(found, { status: 1 }));
    }
    const policy = path.match(/^\/api\/platform\/policies\/([0-9a-f]{32})(\/[a-z]+)?$/);
    if (policy) {
      const found = policies.find((p) => p.id === policy[1]);
      if (!found) return problem(404, "not_found", "Permission set not found");
      if (method === "GET") return json(200, found);
      if (method === "PUT") return json(200, Object.assign(found, body as object));
      if (policy[2] === "/archive") return json(200, Object.assign(found, { status: 2 }));
    }
    if (method === "POST" && path === `${base}/access-preview`) {
      return json(200, {
        subjects: [
          {
            id: hex(801),
            name: "Set 1",
            kind: "policy",
            licenceType: "FULL",
            companies: [
              {
                companyId: hex(1),
                companyName: "Company One",
                rows: [
                  { feature: "feat:companies", label: "Companies", level: "read" },
                  { feature: "feat:users", label: "Users", level: "outside" },
                ],
              },
            ],
          },
        ],
      });
    }
    return problem(404, "not_found", `No fake route for ${method} ${path}`);
  }

  const apiClient: ApiClient = {
    async fetch(path, init = {}) {
      const url = new URL(path, "http://fake.invalid");
      const method = (init.method ?? "GET").toUpperCase();
      const text = typeof init.body === "string" ? init.body : undefined;
      const body: unknown = text ? JSON.parse(text) : undefined;
      calls.push({ method, path: url.pathname, query: url.searchParams, body });
      return handle(method, url.pathname, url.searchParams, body);
    },
  };

  return {
    apiClient,
    calls,
    failNext(method, prefix, response) {
      failures.push({ method, prefix, response });
    },
  };
}
