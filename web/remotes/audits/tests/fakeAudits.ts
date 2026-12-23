import type { ApiClient } from "@getaudits/host-contract";
import type { AuditRow, ViewOut } from "../src/api/generated/audits/types.gen";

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

/** 009 T22: people seen, a group audit and one start of it (FR-009-25 to 28). */
export const ANA = hex(61);
export const BEN = hex(62);
export const PEOPLE = [
  { id: ANA, name: "Ana Diaz", reference: "S-1", role: "Chef", locationIds: [LONDON], archived: false, updatedAt: "2026-12-01T09:00:00Z" },
  { id: BEN, name: "Ben Ross", reference: "", role: "", locationIds: [], archived: false, updatedAt: "2026-12-01T09:00:00Z" },
];
export const ROUND = hex(91);
export const GROUP_REF = hex(95);
export const GROUPS = [
  {
    id: ROUND,
    name: "Morning round",
    checklists: [
      { id: SAFETY, name: "Fire Safety", available: true, personSeen: "optional" as const },
      { id: FOOD, name: "Food Hygiene", available: true, personSeen: "off" as const },
    ],
    locationIds: [LONDON],
    archived: false,
    updatedAt: "2026-12-01T09:00:00Z",
  },
];
export function groupRun(submitted: number) {
  return {
    groupRef: GROUP_REF,
    groupId: ROUND,
    groupName: "Morning round",
    locationName: "London site",
    auditDate: "2026-12-21",
    done: submitted >= 2,
    audits: [
      { id: hex(2101), reportNo: "R-0101", checklistId: SAFETY, checklistName: "Fire Safety", status: submitted >= 1 ? "submitted" : "in_progress", archived: false, percentage: submitted >= 1 ? 92.4 : null },
      { id: hex(2102), reportNo: "R-0102", checklistId: FOOD, checklistName: "Food Hygiene", status: submitted >= 2 ? "submitted" : "in_progress", archived: false, percentage: submitted >= 2 ? 80 : null },
    ],
  };
}

/** A fake of the audits service (and the platform picks and lookups) behind the host's API client. */
/** Where the fake's question picture links point; each ends with the question id. */
export const PICTURE_BASE = "https://files.example.test/pictures/";

export function fakeAudits(
  initial: AuditRow[],
  options: {
    picks?: typeof PICKS;
    audit?: Record<string, unknown>;
    views?: ViewOut[];
    startable?: Record<string, unknown>[];
    submittedInRun?: number;
  } = {},
) {
  const rows = structuredClone(initial);
  const views: ViewOut[] = structuredClone(options.views ?? []);
  /** One full audit for the run screen; saves follow the service's revision rule. */
  const audit = options.audit ? structuredClone(options.audit) : null;
  const activity: Record<string, unknown>[] = [];
  const calls: Call[] = [];
  const failures: { method: string; prefix: string; response: () => Response; when?: (call: Call) => boolean }[] = [];
  let networkUp = true;

  /** The rows the list filters choose, as the service's filter does for the fields the tests use. */
  function filtered(query: URLSearchParams): AuditRow[] {
    const archived = query.get("archived") === "true";
    const status = query.get("status");
    const search = (query.get("search") ?? "").toLowerCase();
    const company = query.getAll("companyId");
    return rows.filter(
      (r) =>
        r.archived === archived &&
        (!status || r.status === status) &&
        (!company.length || company.includes(r.companyId)) &&
        (!search || `${r.reportNo} ${r.companyName} ${r.checklistName}`.toLowerCase().includes(search)),
    );
  }

  function handle(call: Call): Response {
    const { method, path, query } = call;
    const failure = failures.findIndex((f) => f.method === method && path.startsWith(f.prefix) && (!f.when || f.when(call)));
    if (failure >= 0) return failures.splice(failure, 1)[0]!.response();
    const picture = audit && path.match(new RegExp(`^/api/audits/audits/${audit.id as string}/questions/([0-9a-f]{32})/picture$`));
    if (method === "GET" && picture) return json(200, { url: `${PICTURE_BASE}${picture[1]}.png` });
    if (audit && path === `/api/audits/audits/${audit.id as string}`) {
      if (method === "GET") return json(200, audit);
    }
    if (audit && method === "POST" && path === `/api/audits/audits/${audit.id as string}/attachments`) {
      const { original, ...body } = call.body as {
        questionId: string;
        kind: "photo" | "file";
        fileName: string;
        contentType: string;
        size: number;
        original?: { contentType: string; size: number };
      };
      const list = (audit.attachments ??= []) as Record<string, unknown>[];
      if (list.filter((a) => a.questionId === body.questionId && a.state !== "removed").length >= 20) {
        return problem(422, "too_many_attachments", "A question can hold at most 20 attachments.");
      }
      const id = hex(9000 + list.length + 1);
      const row = { id, ...body, addedAt: "2026-12-18T10:00:00Z", state: "pending", hasOriginal: Boolean(original) };
      list.push(row);
      return json(201, {
        attachment: row,
        upload: { url: "https://files.example/upload", fields: { key: `k/${id}` } },
        originalUpload: original ? { url: "https://files.example/upload", fields: { key: `k/${id}-original` } } : null,
      });
    }
    const attachment = /^\/api\/audits\/attachments\/([0-9a-f]{32})\/(complete|link|remove)$/.exec(path);
    if (audit && attachment) {
      const list = (audit.attachments ?? []) as Record<string, unknown>[];
      const row = list.find((a) => a.id === attachment[1]);
      if (!row) return problem(404, "not_found", "No such attachment");
      if (attachment[2] === "complete") row.state = "stored";
      if (attachment[2] === "remove") row.state = "removed";
      if (attachment[2] === "link") {
        if (query.get("original") === "true") {
          return row.hasOriginal ? json(200, { url: `https://files.example/${row.id as string}-original` }) : problem(404, "no_original", "This file has no separate original");
        }
        return json(200, { url: `https://files.example/${row.id as string}` });
      }
      return json(200, row);
    }
    const lifecycle = audit ? new RegExp(`^/api/audits/audits/${audit.id as string}/(submit|reopen|archive|restore|cancel|activity)$`).exec(path) : null;
    if (audit && lifecycle) {
      const action = lifecycle[1]!;
      const body = call.body as { reason?: string };
      const note = (what: string, after: Record<string, unknown> | null = null) =>
        activity.unshift({ id: hex(7700 + activity.length), at: "2026-12-18T12:00:00Z", action: what, userId: ME, userName: "Dev User", after, before: null });
      if (action === "activity") {
        const page = Number(query.get("page") ?? "1");
        const size = Number(query.get("size") ?? "25");
        return json(200, { items: activity.slice((page - 1) * size, page * size), total: activity.length, page, size });
      }
      if (action === "submit") {
        audit.status = "submitted";
        audit.submittedAt = "2026-12-18T11:30:00Z";
        note("submit", { percentage: audit.percentage });
      } else if (action === "reopen") {
        audit.status = "in_progress";
        audit.submittedAt = null;
        audit.reopenedCount = (audit.reopenedCount as number) + 1;
        note("reopen", { reason: body.reason });
      } else if (action === "archive" || action === "cancel") {
        audit.archived = true;
        audit.archiveReason = action === "cancel" ? "cancelled" : (body.reason ?? null);
        note(action, { archived: true, reason: audit.archiveReason });
      } else {
        audit.archived = false;
        audit.archiveReason = null;
        note("restore", { archived: false, reason: null });
      }
      return json(200, audit);
    }
    if (audit && method === "PUT" && path === `/api/audits/audits/${audit.id as string}/answers`) {
      const body = call.body as { baseRevision: number; changes: { questionId: string; value?: unknown; clear?: boolean; note?: string }[] };
      if (body.baseRevision !== audit.revision) {
        return problem(409, "stale_revision", "The audit changed since it was opened.", { revision: audit.revision });
      }
      const answers = audit.answers as Record<string, { value?: unknown; note?: string | null }>;
      for (const c of body.changes) {
        const prev = answers[c.questionId] ?? {};
        if (c.clear) prev.value = null;
        else if ("value" in c) prev.value = c.value;
        if (c.note !== undefined) prev.note = c.note || null;
        answers[c.questionId] = prev;
      }
      audit.revision = (audit.revision as number) + 1;
      return json(200, { revision: audit.revision, score: 0, maxScore: 0, percentage: null, failedCount: 0 });
    }
    if (method === "GET" && path === "/api/platform/lookups") {
      return json(200, { tags: [], departments: [{ id: DEPT, name: "Kitchen" }] });
    }
    if (method === "GET" && path === "/api/audits/audits/filters") return json(200, FILTERS);
    if (method === "GET" && path === "/api/audits/checklists/startable") return json(200, options.startable ?? STARTABLE);
    const at = path.match(/^\/api\/audits\/people-seen\/at-location\/([0-9a-f]{32})$/);
    if (method === "GET" && at) return json(200, PEOPLE.filter((p) => !p.locationIds.length || p.locationIds.includes(at[1]!)));
    if (method === "GET" && path === "/api/audits/group-audits/startable") {
      const where = query.get("locationId") ?? "";
      return json(200, GROUPS.filter((g) => !g.locationIds.length || g.locationIds.includes(where)));
    }
    if (method === "POST" && path === `/api/audits/group-audits/${ROUND}/start`) return json(201, groupRun(0));
    if (method === "GET" && path === `/api/audits/group-runs/${GROUP_REF}`) return json(200, groupRun(options.submittedInRun ?? 0));
    if (method === "GET" && path === "/api/platform/audit-picks") {
      return json(200, query.get("companyId") === CO_A ? (options.picks ?? PICKS) : { locations: [], users: [], rules: [] });
    }
    if (method === "GET" && path === "/api/platform/audit-setup") {
      return json(200, { fields: query.get("checklistId") === SAFETY ? SETUP_FIELDS : [] });
    }
    if (method === "POST" && path === "/api/audits/audits") return json(201, { id: hex(2001) });
    if (method === "GET" && path === "/api/audits/audits/export") {
      // The list's filters, every page, as the service's CSV (byte order mark, CRLF lines).
      const columns = (query.get("columns") ?? "").split(",");
      const lines = [columns.join(","), ...filtered(query).map((r) => columns.map((c) => String((r as Record<string, unknown>)[c] ?? "")).join(","))];
      return new Response(`\ufeff${lines.join("\r\n")}\r\n`, { status: 200, headers: { "content-type": "text/csv; charset=utf-8" } });
    }
    if (method === "GET" && path === "/api/audits/views") {
      return json(200, views.filter((v) => v.list === query.get("list")));
    }
    if (method === "POST" && path === "/api/audits/views") {
      const body = call.body as { list: string; name: string; query: Record<string, unknown>; shared?: boolean };
      if (views.some((v) => v.mine && v.name.toLowerCase() === body.name.toLowerCase())) {
        return problem(409, "duplicate_name", "You already have a view with this name");
      }
      const view = {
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
    const viewPath = /^\/api\/audits\/views\/([0-9a-f]{32})(\/archive)?$/.exec(path);
    if (viewPath) {
      const found = views.findIndex((v) => v.id === viewPath[1]);
      if (found < 0) return problem(404, "not_found", "View not found");
      if (viewPath[2]) {
        views.splice(found, 1);
        return json(200, {});
      }
      Object.assign(views[found]!, call.body);
      return json(200, views[found]);
    }
    if (method === "GET" && path === "/api/audits/audits") {
      const items = filtered(query);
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
      if (!networkUp) throw new TypeError("Failed to fetch");
      return handle(call);
    },
  };
  return {
    apiClient,
    calls,
    rows,
    audit,
    /** While down, every request fails as if the connection dropped. */
    network(up: boolean) {
      networkUp = up;
    },
    /** The bodies of answer saves, in order. */
    saves(): Record<string, unknown>[] {
      return calls.filter((c) => c.method === "PUT" && c.path.endsWith("/answers")).map((c) => c.body);
    },
    views,
    /** The query of the last request to this path. */
    last(path: string): URLSearchParams {
      const found = calls.filter((c) => c.method === "GET" && c.path === path);
      return found[found.length - 1]!.query;
    },
    /** The query of the last list request. */
    lastList(): URLSearchParams {
      const found = calls.filter((c) => c.method === "GET" && c.path === "/api/audits/audits");
      return found[found.length - 1]!.query;
    },
    /** The next request matching method and path prefix gets this response instead. */
    failNext(method: string, prefix: string, response: () => Response, when?: (call: Call) => boolean) {
      failures.push({ method, prefix, response, ...(when ? { when } : {}) });
    },
  };
}
