import type { ApiClient } from "@getaudits/host-contract";

export type Call = { method: string; path: string; query: URLSearchParams; body: Record<string, unknown> };

export const hex = (n: number) => n.toString(16).padStart(32, "0");
export const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
export const problem = (status: number, code: string, message: string, details: unknown = null) =>
  json(status, { error: { code, message, details, requestId: "req-test" } });

export const AUDIT = hex(1);
export const CHECKLIST = hex(2);
export const OTHER_CHECKLIST = hex(3);
export const LOGO = hex(4);
export const LOCATION = hex(5);
export const COMPANY = hex(6);
export const DEPT = hex(7);

export const PARTS = ["header", "history", "summary", "sections", "failed", "answers", "actions", "setup", "confidentiality"];

export function reportModel(over: Record<string, unknown> = {}) {
  return {
    auditId: AUDIT,
    reportNo: "AUD-000005",
    settingsVersion: 1,
    title: "Audit report",
    description: null,
    confidentiality: "For internal use only.",
    logos: { primary: null, secondary: null },
    parts: PARTS,
    header: {
      checklistName: "Fire safety",
      versionNumber: 3,
      companyName: "Company One",
      locationName: "Site One",
      locationCode: "S-1",
      address: { street: "1 High Street", city: "Pune", state: null, postcode: "411001", country: "India" },
      timeZone: "Asia/Kolkata",
      auditDate: "2027-01-06",
      submittedAt: "2027-01-06T09:30:00Z",
      submittedLocal: "2027-01-06T15:00:00+05:30",
      auditorName: "Ada Lovelace",
      submittedByName: "Ada Lovelace",
    },
    score: { score: 2, maxScore: 3, percentage: 66.7, rating: "poor", ratingLabel: "Poor", failedCount: 1 },
    history: [
      { auditId: hex(90), reportNo: "AUD-000004", auditDate: "2026-12-06", percentage: 80, rating: "needs_improvement", current: false },
      { auditId: AUDIT, reportNo: "AUD-000005", auditDate: "2027-01-06", percentage: 66.7, rating: "poor", current: true },
    ],
    summary: "Site One scored 66.7% (Poor) on Fire safety, with 1 failed answer.",
    sections: [
      { sectionId: hex(20), title: "Doors", score: 1, maxScore: 2, percentage: 50 },
      { sectionId: hex(21), title: "Floors", score: 1, maxScore: 1, percentage: 100 },
    ],
    failed: [
      {
        questionId: hex(10),
        text: "Is the fire door shut?",
        type: "single-choice",
        answer: "No",
        answered: true,
        note: "<b>Wedged</b> open",
        failed: true,
        files: [{ id: hex(60), kind: "photo", fileName: "door.jpg", contentType: "image/jpeg", url: "https://files.example.test/door" }],
      },
    ],
    answers: [
      {
        pageTitle: "Front of house",
        sectionId: hex(20),
        sectionTitle: "Doors",
        items: [
          { questionId: hex(10), text: "Is the fire door shut?", type: "single-choice", answer: "No", answered: true, note: null, failed: true, files: [] },
          { questionId: hex(11), text: "Exit signs lit?", type: "single-choice", answer: "Yes", answered: true, note: null, failed: false, files: [] },
        ],
      },
    ],
    actions: [
      { actionId: hex(30), number: "ACT-000001", title: "Shut the door", status: "open", priority: "High", dueAt: "2027-01-13T11:30:00Z", questionId: hex(10), assignees: ["Grace Hopper"] },
    ],
    setup: [{ name: "Shift", value: "Day" }],
    ...over,
  };
}

const DEFAULT_SETTINGS = {
  title: "Audit report",
  parts: PARTS,
  description: { enabled: false, text: "" },
  confidentiality: { enabled: false, text: "" },
  logos: { primary: null, secondary: null },
};

type Options = { report?: () => Response; summaryError?: boolean };

/** A fake of the reports service, the forms published list and platform lookups. */
export function fakeReports(options: Options = {}) {
  const calls: Call[] = [];
  const state = {
    tenant: { checklistId: null as string | null, version: 1, settings: structuredClone(DEFAULT_SETTINGS), isDefault: true, inherited: false },
    overrides: new Map<string, { version: number; settings: Record<string, unknown> }>(),
    logos: [{ id: LOGO, fileName: "brand.png", contentType: "image/png", size: 100, state: "stored", createdAt: "2027-01-01T00:00:00Z" }],
  };

  function settingsOut(checklistId: string | null) {
    if (checklistId) {
      const o = state.overrides.get(checklistId);
      if (o) return { checklistId, version: o.version, settings: o.settings, isDefault: false, inherited: false };
      return { ...state.tenant, checklistId, inherited: true };
    }
    return state.tenant;
  }

  function handle(c: Call): Response {
    const p = c.path;
    if (c.method === "GET" && p === `/api/reports/reports/${AUDIT}`) return options.report ? options.report() : json(200, reportModel());
    if (c.method === "GET" && p === `/api/reports/reports/${AUDIT}/pdf`) return json(200, { url: "https://files.example.test/report.pdf", expiresAt: "2027-01-06T12:05:00Z" });
    if (c.method === "POST" && p === `/api/reports/reports/${AUDIT}/link`) return json(200, { url: "/api/reports/files/tok", expiresAt: "2027-01-13T12:00:00Z" });
    if (c.method === "GET" && p.startsWith("/api/reports/logos/") && p.endsWith("/link")) return json(200, { url: "https://files.example.test/logo" });
    if (c.method === "GET" && p === "/api/reports/logos") return json(200, { items: state.logos });
    if (c.method === "POST" && p === "/api/reports/logos") {
      const logo = { id: hex(40), fileName: String(c.body.fileName), contentType: String(c.body.contentType), size: Number(c.body.size), state: "pending", createdAt: "2027-01-02T00:00:00Z" };
      return json(201, { logo, upload: { url: "https://store.example.test/upload", fields: { key: "k" } } });
    }
    if (c.method === "POST" && p === `/api/reports/logos/${hex(40)}/complete`) {
      const logo = { id: hex(40), fileName: "new.png", contentType: "image/png", size: 10, state: "stored", createdAt: "2027-01-02T00:00:00Z" };
      state.logos = [logo, ...state.logos];
      return json(200, logo);
    }
    if (c.method === "POST" && p.startsWith("/api/reports/logos/") && p.endsWith("/archive")) {
      const id = p.split("/")[4];
      const inUse = JSON.stringify(state.tenant.settings).includes(id!);
      if (inUse) return problem(409, "logo_in_use", "Report settings still use this logo");
      state.logos = state.logos.filter((l) => l.id !== id);
      return json(200, { id, fileName: "brand.png", contentType: "image/png", size: 100, state: "removed", createdAt: "2027-01-01T00:00:00Z" });
    }
    if (c.method === "GET" && p === "/api/reports/settings") return json(200, settingsOut(null));
    if (c.method === "PUT" && p === "/api/reports/settings") {
      state.tenant = { checklistId: null, version: state.tenant.version + 1, settings: { ...DEFAULT_SETTINGS, ...c.body } as typeof DEFAULT_SETTINGS, isDefault: false, inherited: false };
      return json(200, state.tenant);
    }
    if (c.method === "GET" && p === "/api/reports/settings/checklists") {
      return json(200, { items: [...state.overrides.keys()].map((id) => settingsOut(id)) });
    }
    const override = p.match(/^\/api\/reports\/settings\/checklists\/([0-9a-f]{32})(\/remove)?$/);
    if (override) {
      const id = override[1]!;
      if (c.method === "GET") return json(200, settingsOut(id));
      if (c.method === "PUT") {
        const prev = state.overrides.get(id);
        state.overrides.set(id, { version: (prev?.version ?? 0) + 1, settings: { ...DEFAULT_SETTINGS, ...c.body } });
        return json(200, settingsOut(id));
      }
      if (c.method === "POST" && override[2]) {
        state.overrides.delete(id);
        return json(200, settingsOut(id));
      }
    }
    if (c.method === "POST" && p === "/api/reports/settings/preview") {
      const b = c.body as { title?: string; parts?: string[]; confidentiality?: { enabled: boolean; text: string } };
      return json(
        200,
        reportModel({
          title: b.title,
          parts: b.parts,
          confidentiality: b.confidentiality?.enabled ? b.confidentiality.text : null,
          header: { ...reportModel().header, checklistName: "Sample checklist", locationName: "Sample site" },
        }),
      );
    }
    if (c.method === "GET" && p === "/api/reports/summaries/options") {
      return json(200, {
        companies: [{ id: COMPANY, name: "Company One" }],
        locations: [{ id: LOCATION, name: "North", companyId: COMPANY }],
        checklists: [{ id: CHECKLIST, name: "Fire" }],
        priorities: ["High", "Low"],
        departmentIds: [DEPT],
      });
    }
    if (c.method === "GET" && p === "/api/reports/summaries/audits") {
      if (options.summaryError) return problem(500, "server_error", "boom");
      const filtered = c.query.get("locationId") === LOCATION;
      return json(200, {
        total: filtered ? 1 : 4,
        averagePercentage: filtered ? 90 : 77.5,
        byLocation: [{ id: LOCATION, name: "North", count: 2, averagePercentage: 80 }],
        byChecklist: [{ id: CHECKLIST, name: "Fire", count: 3, averagePercentage: 70 }],
        topFailed: [{ questionId: hex(10), text: "Is the fire door shut?", checklistName: "Fire", count: 2 }],
      });
    }
    if (c.method === "GET" && p === "/api/reports/summaries/actions") {
      return json(200, {
        total: 4,
        overdue: 2,
        byStatus: [{ key: "open", count: 2 }, { key: "in_progress", count: 1 }, { key: "closed", count: 1 }],
        byPriority: [{ key: "High", count: 3 }, { key: "Low", count: 1 }],
        byLocation: [{ id: LOCATION, name: "North", count: 3, overdue: 2 }],
      });
    }
    if (c.method === "GET" && p.startsWith("/api/reports/summaries/") && (p.endsWith("/csv") || p.endsWith("/pdf"))) {
      return new Response("Report,Audit date\n", { status: 200, headers: { "Content-Type": p.endsWith("csv") ? "text/csv" : "application/pdf" } });
    }
    if (c.method === "GET" && p === "/api/forms/published") {
      return json(200, { items: [{ checklistId: CHECKLIST, name: "Fire" }, { checklistId: OTHER_CHECKLIST, name: "Food" }], total: 2, page: 1, size: 100 });
    }
    if (c.method === "GET" && p === "/api/platform/lookups") return json(200, { tags: [], departments: [{ id: DEPT, name: "Kitchen" }] });
    return problem(404, "not_found", `No fake for ${c.method} ${p}`);
  }

  const apiClient: ApiClient = {
    async fetch(path, init = {}) {
      const url = new URL(path, "http://fake.invalid");
      const method = (init.method ?? "GET").toUpperCase();
      const body = typeof init.body === "string" && init.body ? (JSON.parse(init.body) as Record<string, unknown>) : {};
      const call = { method, path: url.pathname, query: url.searchParams, body };
      calls.push(call);
      return handle(call);
    },
  };
  return {
    apiClient,
    calls,
    state,
    last(method: string, path: string): Call | undefined {
      return calls.filter((c) => c.method === method && c.path === path).at(-1);
    },
  };
}
