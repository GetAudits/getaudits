import type { ApiClient } from "@getaudits/host-contract";
import type { ActionOut, ViewOut } from "../src/api/generated/actions/types.gen";

export type Call = { method: string; path: string; query: URLSearchParams; body: Record<string, unknown> };

export const hex = (n: number) => n.toString(16).padStart(32, "0");
export const ME = "00000000000000000000000000000d01"; // the fake host's user
export const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
export const problem = (status: number, code: string, message: string, details: unknown = null) =>
  json(status, { error: { code, message, details, requestId: "req-test" } });

export const CO_A = hex(1);
export const LONDON = hex(11);
export const KOLKATA = hex(12);
export const SAFETY = hex(21);
export const DEPT = hex(31);
export const GRACE = hex(41);
export const QUESTION = hex(61);

export function row(n: number, over: Partial<ActionOut> = {}): ActionOut {
  return {
    id: hex(1000 + n),
    number: `ACT-${String(n).padStart(6, "0")}`,
    title: `Fix item ${n}`,
    description: "",
    source: "audit",
    status: "open",
    overdue: false,
    archived: false,
    actionType: "Corrective",
    configurationId: hex(81),
    configurationVersion: 1,
    priority: { id: hex(91), label: "High", color: "red" },
    dueAt: "2027-01-12T09:00:00Z",
    timeZone: "Europe/London",
    companyId: CO_A,
    companyName: "Company A",
    locationId: LONDON,
    locationName: "London site",
    checklistId: SAFETY,
    checklistName: "Fire Safety",
    versionId: hex(71),
    departmentIds: [DEPT],
    auditId: hex(2001),
    reportNo: "AUD-000001",
    auditDate: "2027-01-11",
    questionId: QUESTION,
    questionText: "Exits clear?",
    repeatOf: null,
    duplicateOf: null,
    raisedBy: ME,
    raisedByName: "Dev User",
    raisedAt: "2027-01-11T09:00:00Z",
    assignees: [{ userId: GRACE, name: "Grace Hopper", email: null }],
    customFields: {},
    resolution: {},
    revision: 1,
    createdAt: "2027-01-11T09:00:00Z",
    updatedAt: "2027-01-11T09:00:00Z",
    ...over,
  } as ActionOut;
}

export const FILTERS = {
  companies: [{ id: CO_A, name: "Company A" }],
  locations: [
    { id: KOLKATA, name: "Kolkata site" },
    { id: LONDON, name: "London site" },
  ],
  checklists: [{ id: SAFETY, name: "Fire Safety" }],
  assignees: [
    { id: ME, name: "Dev User" },
    { id: GRACE, name: "Grace Hopper" },
  ],
  actionTypes: ["Corrective", "Preventive"],
  priorities: ["High", "Low"],
  departmentIds: [DEPT],
};

/** A fake of the actions service (and the platform lookups) behind the host's API client. */
export function fakeActions(initial: ActionOut[], options: { views?: ViewOut[] } = {}) {
  const rows = structuredClone(initial);
  const views: ViewOut[] = structuredClone(options.views ?? []);
  const calls: Call[] = [];
  const failures: { method: string; prefix: string; response: () => Response }[] = [];

  function matches(r: ActionOut, query: URLSearchParams, withStatus: boolean): boolean {
    const archived = query.get("archived") === "true";
    const status = query.getAll("status");
    const search = (query.get("search") ?? "").toLowerCase();
    const location = query.getAll("locationId");
    const assignment = query.get("assignment") ?? "all";
    return (
      r.archived === archived &&
      (!withStatus || !status.length || status.some((s) => (s === "overdue" ? r.overdue : r.status === s))) &&
      (!location.length || location.includes(r.locationId)) &&
      (assignment !== "mine" || r.assignees.some((a) => a.userId === ME)) &&
      (assignment !== "raised" || r.raisedBy === ME) &&
      (!search || `${r.number} ${r.title} ${r.locationName}`.toLowerCase().includes(search))
    );
  }

  function handle(call: Call): Response {
    const { method, path, query } = call;
    const failure = failures.findIndex((f) => f.method === method && path.startsWith(f.prefix));
    if (failure >= 0) return failures.splice(failure, 1)[0]!.response();
    if (method === "GET" && path === "/api/platform/lookups") {
      return json(200, { tags: [], departments: [{ id: DEPT, name: "Kitchen" }] });
    }
    if (method === "GET" && path === "/api/actions/actions/filters") return json(200, FILTERS);
    if (method === "GET" && path === "/api/actions/actions/overview") {
      const seen = rows.filter((r) => matches(r, query, false));
      const count = (s: string) => seen.filter((r) => r.status === s).length;
      return json(200, {
        all: seen.length,
        open: count("open"),
        inProgress: count("in_progress"),
        submitted: count("submitted"),
        rejected: count("rejected"),
        closed: count("closed"),
        overdue: seen.filter((r) => r.overdue).length,
      });
    }
    if (method === "GET" && path === "/api/actions/actions/export") {
      const keys = (query.get("columns") ?? "").split(",");
      const lines = rows.filter((r) => matches(r, query, true)).map((r) => keys.map((k) => String((r as Record<string, unknown>)[k] ?? "")).join(","));
      return new Response(`\uFEFF${[keys.join(","), ...lines].join("\r\n")}\r\n`, {
        status: 200,
        headers: { "Content-Type": "text/csv; charset=utf-8" },
      });
    }
    if (method === "GET" && path === "/api/actions/actions") {
      const items = rows.filter((r) => matches(r, query, true));
      const page = Number(query.get("page") ?? 1);
      const size = Number(query.get("size") ?? 25);
      return json(200, { items: items.slice((page - 1) * size, page * size), total: items.length, page, size });
    }
    const restore = /^\/api\/actions\/actions\/([0-9a-f]{32})\/restore$/.exec(path);
    if (method === "POST" && restore) {
      const found = rows.find((r) => r.id === restore[1]);
      if (!found) return problem(404, "not_found", "Action not found");
      found.archived = false;
      return json(200, found);
    }
    if (method === "GET" && path === "/api/actions/views") {
      return json(200, views.filter((v) => v.list === query.get("list")));
    }
    if (method === "POST" && path === "/api/actions/views") {
      const body = call.body as { list: string; name: string; query: Record<string, unknown>; shared?: boolean };
      if (views.some((v) => v.mine && v.name.toLowerCase() === body.name.toLowerCase())) {
        return problem(409, "duplicate_name", "You already have a view with this name");
      }
      const view: ViewOut = {
        id: hex(5000 + views.length + 1),
        list: body.list,
        name: body.name,
        query: body.query,
        shared: body.shared ?? false,
        mine: true,
        ownerName: "Dev User",
        updatedAt: "2027-01-11T09:00:00Z",
      } as ViewOut;
      views.push(view);
      return json(201, view);
    }
    const view = /^\/api\/actions\/views\/([0-9a-f]{32})(\/archive)?$/.exec(path);
    if (view) {
      const found = views.findIndex((v) => v.id === view[1]);
      if (found < 0) return problem(404, "not_found", "View not found");
      if (view[2]) {
        views.splice(found, 1);
        return json(200, {});
      }
      Object.assign(views[found]!, call.body);
      return json(200, views[found]);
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
    views,
    /** The query of the last request to a path. */
    last(path: string): URLSearchParams {
      const found = calls.filter((c) => c.method === "GET" && c.path === path);
      return found[found.length - 1]!.query;
    },
    /** The next request matching method and path prefix gets this response instead. */
    failNext(method: string, prefix: string, response: () => Response) {
      failures.push({ method, prefix, response });
    },
  };
}
