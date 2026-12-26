import { TAG_LABELS } from "./fakeAccess";
import type { ApiClient } from "@getaudits/host-contract";
import type { RoleOut, UserOut } from "../src/api/generated/types.gen";

export type Call = { method: string; path: string; query: URLSearchParams; body: unknown };

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

export const problem = (status: number, code: string, message: string) =>
  json(status, { error: { code, message, details: null, requestId: "req-test" } });

const hex = (n: number) => n.toString(16).padStart(32, "0");
const T0 = "2026-12-01T09:00:00Z";

export function makeUser(n: number, overrides: Partial<UserOut> = {}): UserOut {
  return {
    id: hex(n),
    name: `Person ${String(n).padStart(2, "0")}`,
    firstName: "Person",
    lastName: String(n).padStart(2, "0"),
    email: `person${n}@example.test`,
    mobileCountryCode: null,
    phone: null,
    status: 1,
    displayStatus: "active",
    licenceType: "LITE",
    roleId: hex(900),
    roleName: "Auditor",
    tags: [],
    reportsToUserId: null,
    reportsToName: null,
    responsibleLocationIds: [],
    licenceExpiresAt: null,
    lastActiveAt: T0,
    isOwner: false,
    createdAt: T0,
    updatedAt: T0,
    ...overrides,
  };
}

export function makeRole(n: number, name: string, licenceType: string): RoleOut {
  return {
    id: hex(900 + n),
    name,
    description: null,
    licenceType,
    isSystem: n < 4,
    status: 1,
    policies: [{ id: hex(800 + n), name, licenceType }],
    userCount: 0,
    createdAt: T0,
    updatedAt: T0,
  };
}

export const ROLES: RoleOut[] = [
  makeRole(0, "Auditor", "LITE"),
  makeRole(1, "Admin", "FULL"),
  makeRole(2, "Guest", "GUEST"),
  makeRole(3, "Owner", "FULL"),
  makeRole(4, "Visitor", "GUEST"),
];

export type FakeUsers = {
  apiClient: ApiClient;
  calls: Call[];
  users: UserOut[];
  failNext: (method: string, prefix: string, response: () => Response) => void;
};

/** In-memory stand-in for the platform service's users, roles, seats and preview endpoints. */
export function createFakeUsers(users: UserOut[], roles: RoleOut[] = ROLES): FakeUsers {
  const calls: Call[] = [];
  const failures: { method: string; prefix: string; response: () => Response }[] = [];
  let next = 500;

  function handle(method: string, path: string, query: URLSearchParams, body: unknown): Response {
    const failure = failures.findIndex((f) => f.method === method && path.startsWith(f.prefix));
    if (failure >= 0) return failures.splice(failure, 1)[0]!.response();
    const base = "/api/platform";
    if (method === "GET" && path === "/api/platform/tag-labels") return json(200, TAG_LABELS);
    if (method === "GET" && path === `${base}/users`) {
      const status = query.get("status");
      let rows = users.filter((u) => (status ? u.displayStatus === status : u.displayStatus !== "archived"));
      const licence = query.get("licence");
      if (licence) rows = rows.filter((u) => u.licenceType === licence);
      const role = query.get("roleId");
      if (role) rows = rows.filter((u) => u.roleId === role);
      const desc = query.get("sort")?.startsWith("-");
      rows = [...rows].sort((a, b) => a.name.localeCompare(b.name) * (desc ? -1 : 1));
      const size = Number(query.get("size") ?? 25);
      const page = Number(query.get("page") ?? 1);
      const items = rows.slice((page - 1) * size, page * size);
      return json(200, { items, total: rows.length, totalPages: Math.ceil(rows.length / size), page, size });
    }
    if (method === "GET" && path === `${base}/users/people-tree`) {
      const items = users
        .filter((u) => u.status !== 2)
        .map((u) => ({ id: u.id, name: u.name, reportsToUserId: u.reportsToUserId }));
      return json(200, { items });
    }
    if (method === "GET" && path === `${base}/licence-seats`) {
      return json(200, {
        tiers: [
          { licenceType: "FULL", used: 2, seats: 5, available: 3 },
          { licenceType: "LITE", used: 7, seats: null, available: null },
          { licenceType: "GUEST", used: 0, seats: 0, available: 0 },
        ],
        noAccessCount: 1,
      });
    }
    if (method === "GET" && path === `${base}/roles`) {
      const licence = query.get("licence");
      const found = roles.filter((r) => !licence || r.licenceType === licence);
      const size = Number(query.get("size") ?? 25);
      const page = Number(query.get("page") ?? 1);
      const items = found.slice((page - 1) * size, page * size);
      return json(200, { items, total: found.length, totalPages: Math.ceil(found.length / size), page, size });
    }
    if (method === "POST" && path === `${base}/access-preview`) {
      return json(200, {
        subjects: [
          {
            id: hex(800),
            name: "Set",
            kind: "policy",
            licenceType: "GUEST",
            companies: [
              {
                companyId: hex(1),
                companyName: "Company One",
                rows: [
                  { feature: "feat:locations", label: "Locations", level: "read" },
                  { feature: "feat:users", label: "Users", level: "off" },
                ],
              },
            ],
          },
        ],
      });
    }
    if (method === "POST" && path === `${base}/users/invite`) {
      const input = body as Record<string, string>;
      const role = roles.find((r) => r.id === input.roleId);
      const user = makeUser(next++, {
        name: `${input.firstName} ${input.lastName}`,
        email: input.email,
        licenceType: input.licenceType!,
        roleId: input.roleId ?? null,
        roleName: role?.name ?? null,
        status: 3,
        displayStatus: "invited",
        lastActiveAt: null,
      });
      users.push(user);
      return json(201, user);
    }
    const one = path.match(/^\/api\/platform\/users\/([0-9a-f]{32})(\/[a-z/-]+)?$/);
    if (one) {
      const user = users.find((u) => u.id === one[1]);
      if (!user) return problem(404, "not_found", "User not found");
      const action = one[2];
      if (method === "PUT" && !action) {
        Object.assign(user, body as object);
        return json(200, user);
      }
      if (method === "POST" && action === "/second-step/reset") {
        Object.assign(user, { secondStepOn: false });
        return new Response(null, { status: 204 });
      }
      if (method === "POST" && action === "/archive") {
        Object.assign(user, { status: 2, displayStatus: "archived" });
        return json(200, user);
      }
      if (method === "POST" && action === "/restore") {
        Object.assign(user, { status: 1, displayStatus: "active" });
        return json(200, user);
      }
      if (method === "POST" && action === "/resend-invite") return json(200, user);
      if (method === "GET" && action === "/activity") {
        const items = [
          { id: hex(70), at: T0, action: "invite", userId: hex(1), userName: "Admin", before: null, after: {} },
        ];
        return json(200, { items, total: 1, totalPages: 1, page: 1, size: 50 });
      }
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
    users,
    failNext(method, prefix, response) {
      failures.push({ method, prefix, response });
    },
  };
}
