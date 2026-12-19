import { TAG_LABELS } from "./fakeAccess";
import type { ApiClient } from "@getaudits/host-contract";
import type { CompanyOut, HierarchyNodeOut, LocationIn, LocationOut } from "../src/api/generated/types.gen";

/** One request the fake platform received. */
export type Call = { method: string; path: string; query: URLSearchParams; body: unknown };

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function problem(status: number, code: string, message: string, details: unknown = null): Response {
  return json(status, { error: { code, message, details, requestId: "req-test" } });
}

function hexId(n: number): string {
  return n.toString(16).padStart(32, "0");
}

export function makeCompany(n: number, overrides: Partial<CompanyOut> = {}): CompanyOut {
  return {
    id: hexId(n),
    name: `Company ${String(n).padStart(2, "0")}`,
    code: `C${String(n).padStart(3, "0")}`,
    description: null,
    status: 1,
    createdAt: "2026-01-05T09:00:00Z",
    updatedAt: "2026-01-05T09:00:00Z",
    ...overrides,
  } as CompanyOut;
}

export function makeLocation(n: number, overrides: Partial<LocationOut> = {}): LocationOut {
  return {
    id: hexId(5000 + n),
    companyId: hexId(1),
    name: `Location ${String(n).padStart(2, "0")}`,
    code: `L${String(n).padStart(3, "0")}`,
    tags: [],
    street: null,
    city: null,
    state: null,
    postcode: null,
    country: null,
    latitude: null,
    longitude: null,
    timeZone: "Europe/London",
    hierarchyNodeId: null,
    status: 1,
    createdAt: "2026-01-05T09:00:00Z",
    updatedAt: "2026-01-05T09:00:00Z",
    ...overrides,
  } as LocationOut;
}

export function makeNode(n: number, overrides: Partial<HierarchyNodeOut> = {}): HierarchyNodeOut {
  return {
    id: hexId(9000 + n),
    hierarchyTypeId: hexId(8000),
    hierarchyType: "Region",
    parentId: null,
    name: `Region ${n}`,
    code: `R${n}`,
    path: `R${n}`,
    tags: [],
    status: 1,
    ...overrides,
  } as HierarchyNodeOut;
}

/** Zones the fake accepts, like zoneinfo would for these tests. */
const FAKE_ZONES = new Set(["UTC", "Europe/London", "Asia/Kolkata", "America/New_York"]);

export type FakePlatform = {
  apiClient: ApiClient;
  calls: Call[];
  companies: CompanyOut[];
  locations: LocationOut[];
  nodes: HierarchyNodeOut[];
  /** Makes the next matching request fail with this response. */
  failNext: (method: string, pathPrefix: string, response: () => Response) => void;
};

/**
 * In-memory stand-in for the platform service's company endpoints, behind a host ApiClient.
 * Filters and paging follow services/platform (status 1 active, 2 archived; page from 1).
 */
export function createFakePlatform(
  companies: CompanyOut[],
  extra: { locations?: LocationOut[]; nodes?: HierarchyNodeOut[] } = {},
): FakePlatform {
  const locations = extra.locations ?? [];
  const nodes = extra.nodes ?? [];
  const calls: Call[] = [];
  const failures: { method: string; prefix: string; response: () => Response }[] = [];
  let nextId = 1000;

  async function handle(method: string, path: string, query: URLSearchParams, body: unknown): Promise<Response> {
    const failure = failures.findIndex((f) => f.method === method && path.startsWith(f.prefix));
    if (failure >= 0) return failures.splice(failure, 1)[0]!.response();

    if (method === "GET" && path === "/api/platform/tag-labels") return json(200, TAG_LABELS);
    if (method === "GET" && path === "/api/platform/companies") {
      const page = Number(query.get("page") ?? 1);
      const size = Number(query.get("size") ?? 20);
      const status = Number(query.get("status") ?? 1);
      const search = (query.get("search") ?? "").toLowerCase();
      const code = query.get("code") ?? "";
      const matching = companies
        .filter((c) => c.status === status)
        .filter((c) => !search || c.name.toLowerCase().includes(search) || c.code.toLowerCase().includes(search))
        .filter((c) => !code || c.code === code)
        .sort((a, b) => a.name.localeCompare(b.name));
      const items = matching.slice((page - 1) * size, page * size);
      return json(200, { items, total: matching.length, totalPages: Math.ceil(matching.length / size), page, size });
    }

    if (method === "POST" && path === "/api/platform/companies") {
      const input = body as { name: string; code?: string | null; description?: string | null };
      if (input.code && companies.some((c) => c.code === input.code)) {
        return problem(409, "duplicate_code", "A company with this code already exists");
      }
      const created = makeCompany(nextId++, {
        name: input.name,
        code: input.code || `GEN${nextId}`,
        description: input.description ?? null,
      });
      companies.push(created);
      return json(201, created);
    }

    const archive = path.match(/^\/api\/platform\/companies\/([0-9a-f]{32})\/archive$/);
    if (method === "POST" && archive) {
      const company = companies.find((c) => c.id === archive[1]);
      if (!company) return problem(404, "not_found", "Company not found");
      company.status = 2;
      return json(200, company);
    }

    const one = path.match(/^\/api\/platform\/companies\/([0-9a-f]{32})$/);
    if (method === "PUT" && one) {
      const company = companies.find((c) => c.id === one[1]);
      if (!company) return problem(404, "not_found", "Company not found");
      const input = body as { name: string; code?: string | null; description?: string | null };
      if (input.code && companies.some((c) => c.code === input.code && c.id !== company.id)) {
        return problem(409, "duplicate_code", "A company with this code already exists");
      }
      company.name = input.name;
      company.description = input.description ?? null;
      if (input.code) company.code = input.code;
      return json(200, company);
    }

    if (method === "GET" && path === "/api/platform/hierarchy-nodes") return json(200, nodes);

    if (method === "GET" && path === "/api/platform/locations") {
      const page = Number(query.get("page") ?? 1);
      const size = Number(query.get("size") ?? 20);
      const status = Number(query.get("status") ?? 1);
      const search = (query.get("search") ?? "").toLowerCase();
      const code = query.get("code") ?? "";
      const tags = query.getAll("tags");
      const matching = locations
        .filter((l) => l.status === status)
        .filter((l) => !search || l.name.toLowerCase().includes(search) || l.code.toLowerCase().includes(search))
        .filter((l) => !code || l.code === code)
        .filter((l) => tags.every((t) => l.tags.includes(t)))
        .sort((a, b) => a.name.localeCompare(b.name));
      const items = matching.slice((page - 1) * size, page * size);
      return json(200, { items, total: matching.length, totalPages: Math.ceil(matching.length / size), page, size });
    }

    const checkLocation = (input: LocationIn, selfId?: string): Response | null => {
      if (!FAKE_ZONES.has(input.timeZone)) {
        return problem(422, "validation_error", "Request validation failed", [
          { loc: ["body", "timeZone"], message: `Value error, unknown time zone: '${input.timeZone}'`, type: "value_error" },
        ]);
      }
      if (input.hierarchyNodeId && !nodes.some((n) => n.id === input.hierarchyNodeId)) {
        return problem(422, "unknown_hierarchy_node", "Hierarchy node does not exist");
      }
      if (input.code && locations.some((l) => l.code === input.code && l.id !== selfId)) {
        return problem(409, "duplicate_code", "A location with this code already exists");
      }
      return null;
    };

    if (method === "POST" && path === "/api/platform/locations") {
      const input = body as LocationIn;
      const bad = checkLocation(input);
      if (bad) return bad;
      const { code, ...rest } = input;
      const created = makeLocation(nextId++, { ...rest, code: code || `GEN${nextId}` } as Partial<LocationOut>);
      locations.push(created);
      return json(201, created);
    }

    const locArchive = path.match(/^\/api\/platform\/locations\/([0-9a-f]{32})\/archive$/);
    if (method === "POST" && locArchive) {
      const location = locations.find((l) => l.id === locArchive[1]);
      if (!location) return problem(404, "not_found", "Location not found");
      location.status = 2;
      return json(200, location);
    }

    const loc = path.match(/^\/api\/platform\/locations\/([0-9a-f]{32})$/);
    if (method === "PUT" && loc) {
      const location = locations.find((l) => l.id === loc[1]);
      if (!location) return problem(404, "not_found", "Location not found");
      const input = body as LocationIn;
      const bad = checkLocation(input, location.id);
      if (bad) return bad;
      const { code, ...rest } = input;
      Object.assign(location, rest, code ? { code } : {});
      return json(200, location);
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
    companies,
    locations,
    nodes,
    failNext(method, prefix, response) {
      failures.push({ method, prefix, response });
    },
  };
}

export { problem as problemResponse };
