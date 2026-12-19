import type { ApiClient } from "@getaudits/host-contract";
import type { OccurrenceOut, ScheduleOut } from "../src/api/generated/schedules/types.gen";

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

const STATUSES = ["in_progress", "to_do", "due_soon", "missed", "completed", "skipped"] as const;

export function occurrence(n: number, over: Partial<OccurrenceOut> = {}): OccurrenceOut {
  return {
    id: hex(1000 + n),
    scheduleId: hex(500),
    title: `Walk ${n}`,
    category: "Safety",
    frequency: "weekly",
    interval: 1,
    companyId: CO_A,
    companyName: "Company A",
    locationId: LONDON,
    locationName: "London site",
    timeZone: "Europe/London",
    checklistId: SAFETY,
    checklistName: "Fire Safety",
    assignees: [{ id: ME, name: "Dev User" }],
    mode: "any",
    startsAt: "2027-01-11T09:00:00Z",
    endsAt: "2027-01-11T11:00:00Z",
    status: "to_do",
    locked: false,
    edited: false,
    auditId: null,
    startedBy: null,
    startedByName: null,
    startedAt: null,
    completedAt: null,
    skipReason: null,
    skippedByName: null,
    skippedAt: null,
    ...over,
  };
}

export const FILTERS = {
  companies: [{ id: CO_A, name: "Company A" }],
  locations: [
    { id: KOLKATA, name: "Kolkata site" },
    { id: LONDON, name: "London site" },
  ],
  checklists: [{ id: SAFETY, name: "Fire Safety" }],
  assignees: [{ id: ME, name: "Dev User" }],
  createdBy: [{ id: ME, name: "Dev User" }],
  startedBy: [],
  categories: ["Safety"],
  departmentIds: [DEPT],
};

/**
 * A fake of the schedules service (and the platform lookups) behind the host's API client. The
 * occurrence list filters by status and search as the server does and always returns counts.
 */
export function schedule(n: number, over: Partial<ScheduleOut> = {}): ScheduleOut {
  return {
    id: hex(500 + n),
    companyId: CO_A,
    companyName: "Company A",
    title: `Schedule ${n}`,
    titleEdited: true,
    category: "Safety",
    description: "",
    locationPicks: { tagIds: [], locationIds: [LONDON] },
    checklistPicks: { departmentIds: [], checklistIds: [SAFETY] },
    assigneePicks: { userIds: [ME], tagIds: [] },
    assigneeMode: "any",
    responsibleOnly: false,
    rule: { kind: "weekly", interval: 1, start: "2027-01-04", weekdays: [0], end: "never" },
    startTime: "09:00",
    durationMinutes: 120,
    dueSoonMinutes: 1440,
    remindBeforeStartMinutes: [],
    remindBeforeEndMinutes: [],
    lockDefault: false,
    lateMinutes: 0,
    resolved: {
      locations: [{ id: LONDON, name: "London site", timeZone: "Europe/London", companyId: CO_A }],
      checklists: [{ id: SAFETY, name: "Fire Safety", departmentIds: [DEPT], tagIds: [] }],
      assignees: [{ id: ME, name: "Dev User" }],
    },
    horizonUntil: "2027-04-06",
    status: "active",
    occurrenceCount: 13,
    createdBy: ME,
    createdByName: "Dev User",
    createdAt: "2027-01-01T09:00:00Z",
    updatedAt: "2027-01-02T09:00:00Z",
    ...over,
  };
}

export const REGION = hex(61);
export const LEADS = hex(62);
export const BEN = hex(41);
export const FOOD = hex(22);
export const TAGS = [
  { id: REGION, name: "North", categoryId: hex(60), categoryName: "Region" },
  { id: LEADS, name: "Leads", categoryId: hex(63), categoryName: "Team" },
];
export const PICKS = {
  locations: [
    { id: LONDON, name: "London site", timeZone: "Europe/London", companyId: CO_A, tags: ["Region: North"] },
    { id: KOLKATA, name: "Kolkata site", timeZone: "Asia/Kolkata", companyId: CO_A, tags: [] },
  ],
  users: [
    { id: BEN, name: "Ben Lead", tags: ["Team: Leads"] },
    { id: ME, name: "Dev User", tags: [] },
  ],
};
export const PUBLISHED = [
  { checklistId: SAFETY, versionId: hex(71), number: 1, name: "Fire Safety", departmentIds: [DEPT], tagIds: [], maxScore: 10, questionCount: 5, sectionCount: 1, publishedAt: "2027-01-01T09:00:00Z" },
  { checklistId: FOOD, versionId: hex(72), number: 2, name: "Food Hygiene", departmentIds: [], tagIds: [], maxScore: 20, questionCount: 8, sectionCount: 2, publishedAt: "2027-01-01T09:00:00Z" },
];

export function fakeSchedules(initial: OccurrenceOut[], schedules: ScheduleOut[] = []) {
  const rows = [...initial];
  let previewCount = 13;
  const calls: Call[] = [];
  const failures: { method: string; prefix: string; response: () => Response }[] = [];

  function handle(call: Call): Response {
    const { method, path, query } = call;
    const failure = failures.findIndex((f) => f.method === method && path.startsWith(f.prefix));
    if (failure >= 0) return failures.splice(failure, 1)[0]!.response();
    if (method === "GET" && path === "/api/platform/lookups") {
      return json(200, { tags: TAGS, departments: [{ id: DEPT, name: "Kitchen" }] });
    }
    if (method === "GET" && path === "/api/platform/schedule-picks") {
      return json(200, query.get("companyId") === CO_A ? PICKS : { locations: [], users: [] });
    }
    if (method === "GET" && path === "/api/forms/published") {
      return json(200, { items: PUBLISHED, total: PUBLISHED.length, page: 1, size: 100 });
    }
    if (method === "GET" && path === "/api/platform/users/responsible") {
      return json(200, {
        items: query.getAll("locationIds").map((loc) => ({
          locationId: loc,
          users: loc === LONDON ? [{ id: ME, name: "Dev User" }] : [],
        })),
      });
    }
    if (method === "POST" && path === "/api/schedules/schedules/preview") {
      const resolved = call.body.resolved as { locations: { id: string; name: string }[]; checklists: { id: string; name: string }[] };
      const counts = resolved.locations.flatMap((l) =>
        resolved.checklists.map((c) => ({
          locationId: l.id,
          locationName: l.name,
          checklistId: c.id,
          checklistName: c.name,
          count: previewCount,
        })),
      );
      return json(200, {
        total: counts.reduce((n, c) => n + c.count, 0),
        counts,
        first: [],
        horizonUntil: "2027-04-06",
        suggestedTitle: "Weekly Fire Safety",
      });
    }
    if (method === "POST" && path === "/api/schedules/schedules") {
      return json(201, schedule(9, { title: "Weekly Fire Safety" }));
    }
    const one = /^\/api\/schedules\/schedules\/([0-9a-f]{32})$/.exec(path);
    if (one) {
      const found = schedules.find((s) => s.id === one[1]);
      if (!found) return problem(404, "not_found", "Schedule not found");
      if (method === "GET") return json(200, found);
      if (method === "PUT") return json(200, found);
    }
    if (method === "GET" && path === "/api/schedules/occurrences/filters") return json(200, FILTERS);
    if (method === "GET" && path === "/api/schedules/schedules") {
      const status = query.get("status") ?? "active";
      const items = schedules.filter((s) => s.status === status);
      return json(200, { items, total: items.length, page: 1, size: 25 });
    }
    if (method === "GET" && path === "/api/schedules/occurrences") {
      const search = (query.get("search") ?? "").toLowerCase();
      const location = query.get("locationId");
      const matching = rows.filter(
        (r) =>
          (!search || `${r.title} ${r.locationName} ${r.checklistName}`.toLowerCase().includes(search)) &&
          (!location || r.locationId === location),
      );
      const counts = Object.fromEntries(STATUSES.map((s) => [s, matching.filter((r) => r.status === s).length]));
      const statuses = query.getAll("status");
      const shown = statuses.length ? matching.filter((r) => statuses.includes(r.status)) : matching;
      const page = Number(query.get("page") ?? 1);
      const size = Number(query.get("size") ?? 25);
      return json(200, {
        items: shown.slice((page - 1) * size, page * size),
        total: shown.length,
        page,
        size,
        counts,
      });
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
    /** Occurrences the preview reports per location and checklist. */
    setPreviewCount(n: number) {
      previewCount = n;
    },
    /** The body of the last request to the path with the method. */
    lastBody(method: string, path: string): Record<string, unknown> {
      const found = calls.filter((c) => c.method === method && c.path === path);
      return found[found.length - 1]!.body;
    },
    /** Makes the next matching request fail with the given response. */
    failNext(method: string, prefix: string, response: () => Response) {
      failures.push({ method, prefix, response });
    },
    lastList(): URLSearchParams {
      const list = calls.filter((c) => c.method === "GET" && c.path === "/api/schedules/occurrences");
      return list[list.length - 1]!.query;
    },
  };
}
