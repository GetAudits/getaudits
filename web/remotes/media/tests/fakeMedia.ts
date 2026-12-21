import type { ApiClient } from "@getaudits/host-contract";

export type Call = { method: string; path: string; query: URLSearchParams; body: Record<string, unknown> };

export const hex = (n: number) => n.toString(16).padStart(32, "0");
export const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
export const problem = (status: number, code: string, message: string, details: unknown = null) =>
  json(status, { error: { code, message, details, requestId: "req-test" } });

export const NOW = "2027-01-06T09:30:00Z";
const M = "/api/media";

export const COMPANY = { id: hex(1), name: "Company One" };
export const LOCATION = { id: hex(2), name: "Site One" };
export const CHECKLIST = { id: hex(3), name: "Fire safety" };
export const PERSON = { id: hex(4), name: "Grace Hopper" };
export const QUESTION = { id: hex(5), name: "Is the fire door closed?" };
export const DEPARTMENT = { id: hex(6), name: "Kitchen" };
export const TAG = { id: hex(7), name: "Fire" };

export function item(n: number, over: Record<string, unknown> = {}) {
  return {
    id: hex(100 + n),
    source: "audit",
    recordId: hex(200 + n),
    kind: "photo",
    contentType: "image/png",
    fileName: `photo-${n}.png`,
    size: 2048,
    capturedBy: PERSON.id,
    capturedByName: PERSON.name,
    capturedAt: "2027-01-05T08:00:00Z",
    questionId: QUESTION.id,
    questionText: QUESTION.name,
    answer: "No",
    comment: "Wedged open",
    failed: true,
    hasComment: true,
    recordTitle: null,
    reportNo: `R-${n}`,
    percentage: 66.7,
    actionStatus: null,
    companyId: COMPANY.id,
    companyName: COMPANY.name,
    locationId: LOCATION.id,
    locationName: LOCATION.name,
    checklistId: CHECKLIST.id,
    checklistName: CHECKLIST.name,
    timeZone: "Europe/London",
    departmentIds: [DEPARTMENT.id],
    tagIds: [TAG.id],
    auditId: hex(200 + n),
    auditDate: "2027-01-05",
    auditorId: PERSON.id,
    auditorName: PERSON.name,
    submittedAt: "2027-01-05T09:00:00Z",
    ...over,
  };
}

export function report(n: number, over: Record<string, unknown> = {}) {
  return {
    id: hex(300 + n),
    title: `Report ${n}`,
    status: "ready",
    itemCount: 3,
    pages: 4,
    size: 40960,
    error: null,
    filters: [],
    createdAt: NOW,
    createdByName: PERSON.name,
    finishedAt: NOW,
    expiresAt: "2027-02-05T09:30:00Z",
    ...over,
  };
}

export type FakeOptions = {
  items?: ReturnType<typeof item>[];
  reports?: ReturnType<typeof report>[];
  /** Status and code to fail one route with, keyed "METHOD path-without-/api/media". */
  fail?: Record<string, { status: number; code: string; message: string }>;
};

/** An in-memory media and platform API behind the host API client. */
export function fakeMedia(options: FakeOptions = {}) {
  const calls: Call[] = [];
  const items = [...(options.items ?? [item(1), item(2, { kind: "video", contentType: "video/mp4", fileName: "walk.mp4" }), item(3, { source: "action", kind: "document", contentType: "application/pdf", fileName: "invoice.pdf", recordTitle: "ACT-7 Fix the door", actionStatus: "open", reportNo: null, percentage: null, failed: false })])];
  const reports = [...(options.reports ?? [])];

  async function handle(method: string, url: URL, body: Record<string, unknown>): Promise<Response> {
    const path = url.pathname;
    const failure = options.fail?.[`${method} ${path.replace(M, "")}`];
    if (failure) return problem(failure.status, failure.code, failure.message);
    if (path === "/api/platform/lookups") return json(200, { departments: [DEPARTMENT], tags: [TAG] });
    if (method === "GET" && path === `${M}/facets`) {
      return json(200, {
        companies: [COMPANY],
        locations: [LOCATION],
        checklists: [CHECKLIST],
        people: [PERSON],
        questions: [QUESTION],
        departmentIds: [DEPARTMENT.id],
        tagIds: [TAG.id],
      });
    }
    if (method === "GET" && path === `${M}/items`) {
      const q = url.searchParams;
      const tab = q.get("tab") ?? "all";
      const text = (q.get("q") ?? "").toLowerCase();
      let seen = items.filter((i) => !text || `${i.fileName} ${i.questionText ?? ""}`.toLowerCase().includes(text));
      if (q.get("failedOnly") === "true") seen = seen.filter((i) => i.failed);
      if (q.get("source")) seen = seen.filter((i) => i.source === q.get("source"));
      const counts = {
        all: seen.length,
        photo: seen.filter((i) => i.kind === "photo").length,
        video: seen.filter((i) => i.kind === "video").length,
        document: seen.filter((i) => i.kind === "document").length,
      };
      const page = Number(q.get("page") ?? "1");
      const size = Number(q.get("pageSize") ?? "24");
      const inTab = seen.filter((i) => tab === "all" || i.kind === tab);
      if (q.get("sort") === "oldest") inTab.reverse();
      return json(200, { items: inTab.slice((page - 1) * size, page * size), total: inTab.length, page, pageSize: size, counts });
    }
    const one = /^\/api\/media\/items\/([0-9a-f]{32})(\/link)?$/.exec(path);
    if (one) {
      const found = items.find((i) => i.id === one[1]);
      if (!found) return problem(404, "not_found", "Media item not found");
      if (one[2]) return json(200, { url: `https://files.test/${found.fileName}`, expiresIn: 300 });
      return json(200, found);
    }
    if (method === "GET" && path === `${M}/reports`) return json(200, { items: reports, total: reports.length });
    if (method === "POST" && path === `${M}/reports`) {
      const ids = body.itemIds as string[];
      if (ids.length > 200) return problem(422, "too_many_items", "A media report holds at most 200 items");
      const made = report(reports.length + 1, { title: body.title, status: "queued", itemCount: ids.length, pages: null, size: null, finishedAt: null, filters: body.filters ?? [] });
      reports.unshift(made);
      return json(202, made);
    }
    const rep = /^\/api\/media\/reports\/([0-9a-f]{32})\/link$/.exec(path);
    if (rep) {
      const found = reports.find((r) => r.id === rep[1]);
      if (!found) return problem(404, "not_found", "Media report not found");
      if (found.status === "expired") return problem(410, "expired", "This media report has expired");
      if (found.status !== "ready") return problem(409, "not_ready", "This media report is not ready yet");
      return json(200, { url: `https://files.test/${found.id}.pdf`, expiresIn: 300 });
    }
    return problem(404, "not_found", `No fake for ${method} ${path}`);
  }

  const apiClient: ApiClient = {
    async fetch(input: string, init: RequestInit = {}) {
      const url = new URL(input, "https://host.test");
      const method = (init.method ?? "GET").toUpperCase();
      const text = typeof init.body === "string" ? init.body : "";
      const body = text ? (JSON.parse(text) as Record<string, unknown>) : {};
      calls.push({ method, path: url.pathname, query: url.searchParams, body });
      return handle(method, url, body);
    },
  };

  return { apiClient, calls, items, reports };
}
