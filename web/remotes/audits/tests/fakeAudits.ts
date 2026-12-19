import type { ApiClient } from "@getaudits/host-contract";
import type { AuditRow } from "../src/api/generated/audits/types.gen";

export type Call = { method: string; path: string; query: URLSearchParams; body: Record<string, unknown> };

export const hex = (n: number) => n.toString(16).padStart(32, "0");
export const ME = "00000000000000000000000000000d01"; // the fake host's user
export const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
export const problem = (status: number, code: string, message: string, details: unknown = null) =>
  json(status, { error: { code, message, details, requestId: "req-test" } });

export const CO_A = hex(1);
export const CO_B = hex(2);
export const LONDON = hex(11);
export const KOLKATA = hex(12);
export const SAFETY = hex(21);
export const FOOD = hex(22);
export const DEPT = hex(31);
export const GRACE = hex(41);

export function row(n: number, over: Partial<AuditRow> = {}): AuditRow {
  return {
    id: hex(1000 + n),
    reportNo: `AUD-${String(n).padStart(6, "0")}`,
    companyId: CO_A,
    companyName: "Company A",
    checklistId: SAFETY,
    checklistName: "Fire Safety",
    versionNumber: 1,
    departmentIds: [DEPT],
    locationId: LONDON,
    locationName: "London site",
    timeZone: "Europe/London",
    auditDate: "2027-01-11",
    updatedAt: "2027-01-11T09:00:00Z",
    auditorId: ME,
    auditorName: "Dev User",
    status: "submitted",
    archived: false,
    score: 8,
    maxScore: 10,
    percentage: 80,
    rating: "needs_improvement",
    failedCount: 1,
    ...over,
  };
}

export const FILTERS = {
  companies: [
    { id: CO_A, name: "Company A" },
    { id: CO_B, name: "Company B" },
  ],
  checklists: [
    { id: SAFETY, name: "Fire Safety", versions: [1, 2] },
    { id: FOOD, name: "Food Hygiene", versions: [1] },
  ],
  locations: [
    { id: KOLKATA, name: "Kolkata site" },
    { id: LONDON, name: "London site" },
  ],
  auditors: [
    { id: ME, name: "Dev User" },
    { id: GRACE, name: "Grace Hopper" },
  ],
  departmentIds: [DEPT],
};

export const OTHER_DEPT = hex(32);
export const LOCKED = hex(23);
export const SITE_FIELD = hex(51);
export const SHIFT_FIELD = hex(52);

export const STARTABLE = [
  { id: SAFETY, name: "Fire Safety", departmentIds: [DEPT], tagIds: [], versionId: hex(71), versionNumber: 2 },
  { id: FOOD, name: "Food Hygiene", departmentIds: [], tagIds: [], versionId: hex(72), versionNumber: 1 },
  { id: LOCKED, name: "Kolkata only", departmentIds: [OTHER_DEPT], tagIds: [], versionId: hex(73), versionNumber: 3 },
];

export const PICKS = {
  locations: [
    { id: LONDON, name: "London site", code: "LON-1", timeZone: "Europe/London", companyId: CO_A, tags: [] },
    { id: KOLKATA, name: "Kolkata site", code: "", timeZone: "Asia/Kolkata", companyId: CO_A, tags: [] },
  ],
  users: [{ id: ME, name: "Dev User", email: null, tags: [] }],
  // "Kolkata only" is available at Kolkata alone (002 FR-002-43).
  rules: [{ id: hex(81), checklistIds: [LOCKED], departmentIds: [], tagIds: [], companyId: null, locationIds: [KOLKATA] }],
};

export const SETUP_FIELDS = [
  { id: SITE_FIELD, fieldName: "site_manager", displayName: "Site manager", fieldType: "text", options: [], defaultValue: null, mandatory: true },
  { id: SHIFT_FIELD, fieldName: "shift", displayName: null, fieldType: "single_choice", options: ["Day", "Night"], defaultValue: "Day", mandatory: false },
];

/** A fake of the audits service (and the platform picks and lookups) behind the host's API client. */
export function fakeAudits(initial: AuditRow[], options: { picks?: typeof PICKS } = {}) {
  const rows = structuredClone(initial);
  const calls: Call[] = [];
  const failures: { method: string; prefix: string; response: () => Response }[] = [];

  function handle(call: Call): Response {
    const { method, path, query } = call;
    const failure = failures.findIndex((f) => f.method === method && path.startsWith(f.prefix));
    if (failure >= 0) return failures.splice(failure, 1)[0]!.response();
    if (method === "GET" && path === "/api/platform/lookups") {
      return json(200, { tags: [], departments: [{ id: DEPT, name: "Kitchen" }] });
    }
    if (method === "GET" && path === "/api/audits/audits/filters") return json(200, FILTERS);
    if (method === "GET" && path === "/api/audits/checklists/startable") return json(200, STARTABLE);
    if (method === "GET" && path === "/api/platform/audit-picks") {
      return json(200, query.get("companyId") === CO_A ? (options.picks ?? PICKS) : { locations: [], users: [], rules: [] });
    }
    if (method === "GET" && path === "/api/platform/audit-setup") {
      return json(200, { fields: query.get("checklistId") === SAFETY ? SETUP_FIELDS : [] });
    }
    if (method === "POST" && path === "/api/audits/audits") return json(201, { id: hex(2001) });
    if (method === "GET" && path === "/api/audits/audits") {
      const archived = query.get("archived") === "true";
      const status = query.get("status");
      const search = (query.get("search") ?? "").toLowerCase();
      const company = query.getAll("companyId");
      const items = rows.filter(
        (r) =>
          r.archived === archived &&
          (!status || r.status === status) &&
          (!company.length || company.includes(r.companyId)) &&
          (!search || `${r.reportNo} ${r.companyName} ${r.checklistName}`.toLowerCase().includes(search)),
      );
      const page = Number(query.get("page") ?? 1);
      const size = Number(query.get("size") ?? 25);
      return json(200, { items: items.slice((page - 1) * size, page * size), total: items.length, page, size });
    }
    const restore = /^\/api\/audits\/audits\/([0-9a-f]{32})\/restore$/.exec(path);
    if (method === "POST" && restore) {
      const found = rows.find((r) => r.id === restore[1]);
      if (!found) return problem(404, "not_found", "Audit not found");
      found.archived = false;
      return json(200, found);
    }
    return problem(404, "not_found", `No fake for ${method} ${path}`);
  }

  const apiClient: ApiClient = {
    async fetch(path, init = {}) {
      const url = new URL(path, "http://fake.invalid");
      const method = (init.method ?? "GET").toUpperCase();
      const body = typeof init.body === "string" ? (JSON.parse(init.body) as Record<string, unknown>) : {};
      const call = { method, path: url.pathname, query: url.searchParams, body };
      calls.push(call);
      return handle(call);
    },
  };
  return {
    apiClient,
    calls,
    rows,
    /** The query of the last list request. */
    lastList(): URLSearchParams {
      const found = calls.filter((c) => c.method === "GET" && c.path === "/api/audits/audits");
      return found[found.length - 1]!.query;
    },
    /** The next request matching method and path prefix gets this response instead. */
    failNext(method: string, prefix: string, response: () => Response) {
      failures.push({ method, prefix, response });
    },
  };
}
