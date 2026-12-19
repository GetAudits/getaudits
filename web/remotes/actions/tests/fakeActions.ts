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

export const ABLE = {
  work: true,
  start: true,
  submit: true,
  review: false,
  reopen: false,
  archive: false,
  restore: false,
  requestExtension: true,
  pendingExtension: false,
  decideExtensions: false,
  evidenceRequirements: ["photo"],
  resolutionRequirements: ["root_cause"],
};

export const CONFIG = {
  id: hex(81),
  name: "Default",
  actionType: "Corrective",
  description: "",
  applyMode: "manual",
  scope: "all",
  scopeChecklistIds: [],
  scopeDepartmentIds: [],
  isDefault: true,
  version: 1,
  status: "active",
  settings: {
    priorityChoices: [
      { id: "high", label: "High", color: "#c62828", dueInValue: 1, dueInUnit: "days", isDefault: false },
      { id: "medium", label: "Medium", color: "#ef6c00", dueInValue: 3, dueInUnit: "days", isDefault: true },
    ],
    usePriority: true,
    includeDueDate: true,
    systemFields: ["description", "priority", "due_date", "assignees", "location", "checklist", "question"],
    mandatoryFields: ["description"],
    customFields: [hex(51)],
    assignmentRules: { allowMultipleAssignees: true, allowIndependentActions: true, createAssigneesWhileRaising: true, allowCreatingWithoutAssignee: false },
  },
  priorityLevels: 2,
  customFieldCount: 1,
  createdByName: null,
  updatedByName: null,
  lastUsedAt: null,
  createdAt: "2027-01-01T00:00:00Z",
  updatedAt: "2027-01-01T00:00:00Z",
};

export const PICKS = {
  locations: [
    { id: LONDON, name: "London site", code: "", timeZone: "Europe/London", companyId: CO_A, tags: [] },
    { id: KOLKATA, name: "Kolkata site", code: "", timeZone: "Asia/Kolkata", companyId: CO_A, tags: [] },
  ],
  users: [
    { id: ME, name: "Dev User", email: null, tags: [] },
    { id: GRACE, name: "Grace Hopper", email: "grace@example.com", tags: [] },
  ],
  fields: [{ id: hex(51), fieldName: "shift", displayName: "Shift", fieldType: "single_choice", options: ["Day", "Night"], defaultValue: null, mandatory: false }],
};

/** A fake of the actions service (and the platform lookups) behind the host's API client. */
export function fakeActions(
  initial: ActionOut[],
  options: {
    views?: ViewOut[];
    abilities?: Partial<typeof ABLE>;
    evidence?: Record<string, unknown>[];
    extensions?: Record<string, unknown>[];
    config?: typeof CONFIG | null;
  } = {},
) {
  let abilities = { ...ABLE, ...options.abilities };
  const evidence = structuredClone(options.evidence ?? []);
  const extensions = structuredClone(options.extensions ?? []);
  const config = options.config === undefined ? CONFIG : options.config;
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
    if (method === "GET" && path === "/api/actions/configurations/match") return json(200, config);
    if (method === "GET" && path === "/api/actions/assignee-rules/match") {
      return json(200, query.get("locationId") === LONDON ? { id: hex(85), name: "London", ruleType: "location", locationIds: [LONDON], checklistIds: [], assignees: [{ userId: GRACE, name: "Grace Hopper" }], isDefault: false, status: "active" } : null);
    }
    if (method === "GET" && path === "/api/platform/action-picks") {
      const asked = query.getAll("fieldIds");
      return json(200, { ...PICKS, fields: PICKS.fields.filter((f) => asked.includes(f.id)) });
    }
    if (method === "POST" && path === "/api/actions/actions") {
      const made = row(900, { id: hex(1900), number: "ACT-000900", title: String(call.body.title ?? "From audit") });
      rows.push(made);
      return json(201, made);
    }
    const one = /^\/api\/actions\/actions\/([0-9a-f]{32})(\/[a-z]+)?$/.exec(path);
    if (one && one[2] !== "/restore") {
      const found = rows.find((r) => r.id === one[1]);
      if (!found) return problem(404, "not_found", "Action not found");
      const step = one[2] ?? "";
      if (method === "GET" && step === "") return json(200, found);
      if (method === "GET" && step === "/abilities") return json(200, abilities);
      if (method === "GET" && step === "/evidence") return json(200, evidence);
      if (method === "GET" && step === "/extensions") return json(200, extensions);
      if (method === "GET" && step === "/activity") {
        return json(200, { items: [{ id: hex(7001), at: "2027-01-11T09:00:00Z", action: "raise", entityId: found.id, userId: ME, userName: "Dev User", before: null, after: null }], total: 1, page: 1, size: 20 });
      }
      if (method === "POST" && step === "/start") {
        found.status = "in_progress";
        abilities = { ...abilities, start: false };
        return json(200, found);
      }
      if (method === "PUT" && step === "/resolution") {
        found.resolution = { root_cause: call.body.rootCause, ...(call.body.estimatedCost !== undefined ? { estimated_cost: call.body.estimatedCost } : {}) };
        return json(200, found);
      }
      if (method === "POST" && step === "/submit") {
        const missing = [
          ...abilities.evidenceRequirements.filter((k) => !evidence.some((e) => e.kind === k && e.state === "stored")),
          ...abilities.resolutionRequirements.filter((k) => !(found.resolution as Record<string, unknown>)[k]),
        ];
        if (missing.length) return problem(422, "missing_items", "Add before submitting", { missing });
        found.status = "submitted";
        abilities = { ...abilities, work: false, submit: false, requestExtension: false };
        return json(200, found);
      }
      if (method === "POST" && (step === "/close" || step === "/reject" || step === "/reopen" || step === "/archive")) {
        found.status = step === "/close" ? "closed" : step === "/reject" ? "rejected" : step === "/reopen" ? "open" : found.status;
        if (step === "/archive") found.archived = true;
        if (step === "/reject") found.rejectedReason = String(call.body.reason);
        return json(200, found);
      }
      if (method === "POST" && step === "/evidence") {
        const id = hex(8000 + evidence.length + 1);
        const item = { id, kind: call.body.kind, note: call.body.note ?? null, fileName: call.body.fileName ?? null, contentType: call.body.contentType ?? null, size: call.body.size ?? null, state: call.body.kind === "note" ? "stored" : "pending", addedBy: ME, addedByName: "Dev User", addedAt: "2027-01-11T10:00:00Z" };
        evidence.push(item);
        return json(201, { evidence: item, upload: call.body.kind === "note" ? null : { url: "https://files.example/upload", fields: { key: `k/${id}` } } });
      }
      if (method === "POST" && step === "/extensions") {
        const item = { id: hex(8500 + extensions.length), actionId: found.id, actionNumber: found.number, actionTitle: found.title, locationName: found.locationName, dueAt: found.dueAt, requestedDueAt: call.body.requestedDueAt, reason: call.body.reason, status: "pending", requestedBy: ME, requestedByEmail: null, requestedByName: "Dev User", decidedBy: null, decidedByName: null, decidedAt: null, decisionNote: null, createdAt: "2027-01-11T10:00:00Z" };
        extensions.push(item);
        abilities = { ...abilities, requestExtension: false, pendingExtension: true };
        return json(201, item);
      }
    }
    const ev = /^\/api\/actions\/evidence\/([0-9a-f]{32})\/(complete|remove|link)$/.exec(path);
    if (ev) {
      const item = evidence.find((e) => e.id === ev[1]);
      if (!item) return problem(404, "not_found", "No such evidence");
      if (ev[2] === "complete") item.state = "stored";
      if (ev[2] === "remove") item.state = "removed";
      if (ev[2] === "link") return json(200, { url: `https://files.example/${ev[1]}` });
      return json(200, item);
    }
    const ext = /^\/api\/actions\/extensions\/([0-9a-f]{32})\/(approve|reject)$/.exec(path);
    if (ext) {
      const item = extensions.find((e) => e.id === ext[1]);
      if (!item) return problem(404, "not_found", "No such request");
      item.status = ext[2] === "approve" ? "approved" : "rejected";
      item.decidedByName = "Dev User";
      item.decisionNote = call.body.reason ?? call.body.note ?? null;
      item.canDecide = false;
      return json(200, item);
    }
    if (method === "GET" && path === "/api/actions/extensions") {
      const tab = query.get("tab") ?? "all";
      const search = (query.get("search") ?? "").toLowerCase();
      const found = extensions.filter((e) =>
        !search || `${e.actionNumber} ${e.actionTitle} ${e.reason} ${e.requestedByName}`.toLowerCase().includes(search),
      );
      const counts: Record<string, number> = { all: found.length, pending: 0, approved: 0, rejected: 0 };
      for (const e of found) counts[e.status as string] = (counts[e.status as string] ?? 0) + 1;
      const items = tab === "all" ? found : found.filter((e) => e.status === tab);
      return json(200, { items, total: items.length, totalPages: items.length ? 1 : 0, page: 1, size: 25, counts });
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
    evidence,
    extensions,
    /** The body of the last request with this method and path. */
    lastBody(method: string, path: string): Record<string, unknown> {
      const found = calls.filter((c) => c.method === method && c.path === path);
      return found[found.length - 1]!.body;
    },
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
