import type { ApiClient } from "@getaudits/host-contract";

export type Call = { method: string; path: string; query: URLSearchParams; body: Record<string, unknown> };

export const hex = (n: number) => n.toString(16).padStart(32, "0");
export const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
export const problem = (status: number, code: string, message: string, details: unknown = null) =>
  json(status, { error: { code, message, details, requestId: "req-test" } });

export const NOW = "2027-01-06T09:30:00Z";
const W = "/api/workflows";

export const ME = hex(3);

export const PICKS = {
  companies: [{ id: hex(1), name: "Company One", code: "C1" }],
  locations: [{ id: hex(2), name: "Site One", code: "S-1", companyId: hex(1), companyName: "Company One" }],
  users: [
    { id: ME, name: "Ada Lovelace", email: "ada@example.test", tags: [] },
    { id: hex(4), name: "Grace Hopper", email: null, tags: [] },
  ],
  roles: [{ id: hex(5), name: "Area manager" }],
  departments: [{ id: hex(7), name: "Kitchen" }],
};

export const CHECKLIST = { checklistId: hex(8), versionId: hex(9), name: "Fire safety", number: 1, publishedAt: NOW, departmentIds: [], tagIds: [], maxScore: 3, questionCount: 2, sectionCount: 1 };

export function level(over: Record<string, unknown> = {}) {
  return { position: 1, approverUserIds: [ME], approverRoleIds: [], submitterManager: false, mode: "one", dueHours: 24, requireSignature: false, ...over };
}

export function workflow(n: number, over: Record<string, unknown> = {}) {
  return {
    id: hex(100 + n),
    kind: "audit",
    name: `Workflow ${n}`,
    companyIds: [],
    locationIds: [],
    checklistIds: [],
    departmentIds: [],
    submitterRoleIds: [],
    scoreBelow: 80,
    anyFailed: false,
    priorities: [],
    actionTypes: [],
    levels: [level()],
    status: "active",
    version: 1,
    pendingCount: 0,
    createdByName: "Ada Lovelace",
    createdAt: NOW,
    updatedByName: "Ada Lovelace",
    updatedAt: NOW,
    archivedAt: null,
    ...over,
  };
}

export function approval(n: number, over: Record<string, unknown> = {}) {
  return {
    id: hex(200 + n),
    kind: "audit",
    recordId: hex(300 + n),
    reference: `A-${n}`,
    workflowId: hex(101),
    workflowName: "Workflow 1",
    status: "pending",
    level: 1,
    levels: 2,
    approverIds: [ME],
    submittedBy: hex(4),
    submittedByName: "Grace Hopper",
    startedAt: "2027-01-05T07:30:00Z",
    levelStartedAt: "2027-01-05T07:30:00Z",
    dueAt: "2027-01-06T07:30:00Z",
    overdue: true,
    youApprove: true,
    decidedAt: null,
    chain: [level(), level({ position: 2, approverUserIds: [], approverRoleIds: [hex(5)], requireSignature: true })],
    steps: [],
    canDecide: true,
    ...over,
  };
}

export type FakeOptions = {
  workflows?: ReturnType<typeof workflow>[];
  approvals?: ReturnType<typeof approval>[];
  /** Status and code to fail one route with, keyed "METHOD path-suffix". */
  fail?: Record<string, { status: number; code: string; message: string }>;
  checklistsForbidden?: boolean;
};

/** An in-memory workflows, platform and forms API behind the host API client. */
export function fakeWorkflows(options: FakeOptions = {}) {
  const calls: Call[] = [];
  const workflows = [...(options.workflows ?? [workflow(1)])];
  const approvals = [...(options.approvals ?? [approval(1)])];

  async function handle(method: string, url: URL, body: Record<string, unknown>): Promise<Response> {
    const path = url.pathname;
    const failure = options.fail?.[`${method} ${path.replace(W, "")}`];
    if (failure) return problem(failure.status, failure.code, failure.message);
    if (path === "/api/platform/workflow-picks") return json(200, PICKS);
    if (path === "/api/forms/published") {
      if (options.checklistsForbidden) return problem(403, "forbidden", "Not allowed");
      return json(200, { items: [CHECKLIST], total: 1, totalPages: 1, page: 1, size: 100 });
    }
    if (method === "GET" && path === `${W}/workflows`) {
      const kind = url.searchParams.get("kind") ?? "audit";
      const status = url.searchParams.get("status") ?? "active";
      const search = (url.searchParams.get("search") ?? "").toLowerCase();
      const items = workflows.filter((w) => w.kind === kind && w.status === status && w.name.toLowerCase().includes(search));
      return json(200, { items, total: items.length, totalPages: 1, page: 1, size: 20 });
    }
    if (method === "POST" && path === `${W}/workflows`) {
      const created = workflow(workflows.length + 1, { ...body, id: hex(150 + workflows.length) });
      workflows.push(created);
      return json(201, created);
    }
    const one = /^\/api\/workflows\/workflows\/([0-9a-f]{32})(\/archive|\/restore)?$/.exec(path);
    if (one) {
      const at = workflows.findIndex((w) => w.id === one[1]);
      if (at < 0) return problem(404, "not_found", "Workflow not found");
      const w = workflows[at]!;
      if (method === "GET") return json(200, w);
      if (method === "PUT") {
        if (body.version !== w.version) return problem(409, "version_conflict", "Someone else changed this workflow; reload and try again");
        workflows[at] = { ...w, ...body, version: w.version + 1 } as typeof w;
        return json(200, workflows[at]);
      }
      workflows[at] = { ...w, status: one[2] === "/archive" ? "archived" : "active" };
      return json(200, workflows[at]);
    }
    if (method === "GET" && path === `${W}/approvals`) {
      const tab = url.searchParams.get("tab") ?? "all";
      const who = url.searchParams.get("approver") ?? "any";
      const seen = approvals.filter((a) => a.status === "pending" && (who === "any" || (who === "me") === a.youApprove));
      const counts = { all: seen.length, audit: seen.filter((a) => a.kind === "audit").length, action: seen.filter((a) => a.kind === "action").length };
      const items = seen.filter((a) => tab === "all" || a.kind === tab);
      return json(200, { items, total: items.length, counts });
    }
    const rec = /^\/api\/workflows\/approvals\/record\/(audit|action)\/([0-9a-f]{32})$/.exec(path);
    if (rec) {
      const a = approvals.find((x) => x.kind === rec[1] && x.recordId === rec[2]);
      return a ? json(200, a) : problem(404, "not_found", "Approval not found");
    }
    const ap = /^\/api\/workflows\/approvals\/([0-9a-f]{32})(\/decision|\/signature)?$/.exec(path);
    if (ap) {
      const at = approvals.findIndex((x) => x.id === ap[1]);
      if (at < 0) return problem(404, "not_found", "Approval not found");
      const a = approvals[at]!;
      if (method === "GET") return json(200, a);
      if (ap[2] === "/signature") return json(200, { url: "https://files.test/upload", fields: { key: "k", policy: "p" }, key: "signature-key" });
      const decision = body.decision === "approve" ? "approved" : "rejected";
      const step = { id: hex(400 + a.steps.length), level: a.level, approverId: ME, approverName: "Ada Lovelace", decision, comment: body.comment ?? null, decidedAt: NOW, signatureUrl: body.signatureKey ? "https://files.test/signature.png" : null };
      const last = decision === "approved" && a.level === a.levels;
      approvals[at] = {
        ...a,
        steps: [...a.steps, step] as typeof a.steps,
        status: decision === "rejected" ? "rejected" : last ? "approved" : "pending",
        level: decision === "approved" && !last ? a.level + 1 : a.level,
        canDecide: false,
        youApprove: false,
      };
      return json(200, approvals[at]);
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

  return { apiClient, calls, workflows, approvals };
}
