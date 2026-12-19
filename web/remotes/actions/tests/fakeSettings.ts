import type { ApiClient } from "@getaudits/host-contract";
import { CO_A, CONFIG, DEPT, GRACE, hex, json, KOLKATA, LONDON, ME, problem, SAFETY, type Call } from "./fakeActions";

export const RULE = {
  id: hex(85),
  name: "London",
  ruleType: "location",
  locationIds: [LONDON],
  checklistIds: [],
  assignees: [{ userId: GRACE, name: "Grace Hopper", email: null }],
  isDefault: false,
  status: "active",
  createdByName: null,
  updatedByName: null,
  createdAt: "2027-01-01T00:00:00Z",
  updatedAt: "2027-01-01T00:00:00Z",
};

export const SETTING_PICKS = {
  locations: [
    { id: LONDON, name: "London site", code: "LDN", timeZone: "Europe/London", companyId: CO_A, companyName: "Company A", tags: [] },
    { id: KOLKATA, name: "Kolkata site", code: "", timeZone: "Asia/Kolkata", companyId: CO_A, companyName: "Company A", tags: [] },
  ],
  users: [
    { id: ME, name: "Dev User", email: null, tags: [] },
    { id: GRACE, name: "Grace Hopper", email: "grace@example.com", tags: [] },
  ],
  fields: [{ id: hex(51), fieldName: "shift", displayName: "Shift", fieldType: "single_choice", options: ["Day", "Night"], defaultValue: null, mandatory: false }],
};

const ACTIVITY = {
  items: [
    {
      id: hex(7101),
      at: "2027-01-02T09:00:00Z",
      action: "update",
      entityId: hex(81),
      userId: ME,
      userName: "Dev User",
      before: { name: "Default", settings: { usePriority: true, allowReopen: true } },
      after: { name: "Default", settings: { usePriority: false, allowReopen: true } },
    },
  ],
  total: 1,
  page: 1,
  size: 25,
};

type Row = Record<string, unknown> & { id: string; name: string; status: string; isDefault: boolean };

/** A fake of action settings, assignee rules, the settings pick list and published checklists. */
export function fakeSettings(options: { checklistsForbidden?: boolean } = {}) {
  const configs: Row[] = [structuredClone(CONFIG) as Row, { ...structuredClone(CONFIG), id: hex(82), name: "Kitchen", isDefault: false } as Row];
  const rules: Row[] = [structuredClone(RULE) as Row, { ...structuredClone(RULE), id: hex(86), name: "Everyone", ruleType: "ad_hoc", locationIds: [], isDefault: true, assignees: [{ userId: null, email: "cara@example.com", name: "Cara Contractor" }] } as Row];
  const calls: Call[] = [];

  function list(rows: Row[], query: URLSearchParams) {
    const status = query.get("status") ?? "active";
    const type = query.get("ruleType");
    const search = (query.get("search") ?? "").toLowerCase();
    const items = rows.filter((r) => r.status === status && (!type || r.ruleType === type) && (!search || r.name.toLowerCase().includes(search)));
    return json(200, { items, total: items.length, page: 1, size: 25 });
  }

  function handle({ method, path, query, body }: Call): Response {
    if (method === "GET" && path === "/api/platform/action-setting-picks") return json(200, SETTING_PICKS);
    if (method === "GET" && path === "/api/platform/lookups") return json(200, { tags: [], departments: [{ id: DEPT, name: "Kitchen" }] });
    if (method === "GET" && path === "/api/forms/published") {
      if (options.checklistsForbidden) return problem(403, "forbidden", "Not allowed: checklist view");
      return json(200, { items: [{ checklistId: SAFETY, name: "Fire Safety", departmentIds: [], number: 1, maxScore: 10, publishedAt: "2027-01-01T00:00:00Z", questionCount: 3 }], total: 1, page: 1, size: 100 });
    }
    for (const [base, rows] of [
      ["/api/actions/configurations", configs],
      ["/api/actions/assignee-rules", rules],
    ] as const) {
      if (method === "GET" && path === `${base}/activity`) return json(200, ACTIVITY);
      if (method === "GET" && path === base) return list(rows, query);
      if (method === "POST" && path === base) {
        if (rows.some((r) => r.status === "active" && r.name.toLowerCase() === String(body.name).toLowerCase())) {
          return problem(409, "name_taken", "Another active configuration has this name");
        }
        const made = { ...body, name: String(body.name), id: hex(900 + rows.length), status: "active", isDefault: false, version: 1, priorityLevels: 0, customFieldCount: 0 } as Row;
        rows.push(made);
        return json(201, made);
      }
      const one = new RegExp(`^${base}/([0-9a-f]{32})(/[a-z-]+)?$`).exec(path);
      if (one) {
        const found = rows.find((r) => r.id === one[1]);
        if (!found) return problem(404, "not_found", "Not found");
        const step = one[2] ?? "";
        if (method === "GET" && step === "") return json(200, found);
        if (method === "GET" && step === "/activity") return json(200, ACTIVITY);
        if (method === "PUT" && step === "") {
          if ("version" in body && body.version !== found.version) {
            return problem(409, "version_conflict", "Someone else saved this configuration; reload it and try again", { version: found.version });
          }
          Object.assign(found, body, "version" in body ? { version: Number(found.version) + 1 } : {});
          return json(200, found);
        }
        if (method === "POST" && step === "/archive") found.status = "archived";
        if (method === "POST" && step === "/restore") found.status = "active";
        if (method === "POST" && step === "/make-default") for (const r of rows) r.isDefault = r.id === found.id;
        return json(200, found);
      }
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
    configs,
    rules,
    lastBody(method: string, path: string): Record<string, unknown> {
      const found = calls.filter((c) => c.method === method && c.path === path);
      return found[found.length - 1]!.body;
    },
  };
}
