import type { ApiClient } from "@getaudits/host-contract";

export type Call = { method: string; path: string; query: URLSearchParams; body: unknown };

export const hex = (n: number) => n.toString(16).padStart(32, "0");
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

export const PANELS = [
  "start",
  "my_upcoming",
  "my_actions",
  "audits_summary",
  "score_summary",
  "score_trend",
  "checklist_scores",
  "locations_attention",
  "top_failures",
];

export function homeModel(over: Record<string, unknown> = {}) {
  return {
    period: { dateFrom: "2026-12-08", dateTo: "2027-01-06" },
    previousPeriod: { dateFrom: "2026-11-08", dateTo: "2026-12-07" },
    auditsSummary: {
      current: { total: 12, completed: 10, inProgress: 2, missed: 1, scheduled: 4 },
      previous: { total: 8, completed: 8, inProgress: 0, missed: 0, scheduled: 3 },
      completedChange: 2,
    },
    scoreSummary: { averageScore: 82.5, previousAverage: 80, change: 2.5, above90: 3, from70To89: 5, below70: 2, locationsNotAudited: 1 },
    scoreTrend: [
      { month: "2026-12-01", averageScore: 80, completed: 6 },
      { month: "2027-01-01", averageScore: 85, completed: 4 },
    ],
    checklistScores: [{ checklistId: hex(2), checklistName: "Kitchen", averageScore: 70, audits: 4 }],
    locationsAttention: [{ locationId: hex(3), locationName: "North", averageScore: 60, audits: 2 }],
    topFailures: [{ checklistId: hex(2), checklistName: "Kitchen", questionId: hex(10), questionText: "Is the door shut?", failed: 3, answered: 10, failureRate: 30 }],
    myUpcoming: [
      { id: hex(20), checklistId: hex(2), checklistName: "Kitchen", locationId: hex(3), locationName: "North", startsAt: "2027-01-07T03:30:00Z", endsAt: "2027-01-07T05:30:00Z", status: "planned", timeZone: "Asia/Kolkata" },
    ],
    myActions: [
      { actionId: hex(30), number: "ACT-7", title: "Fix the door", status: "open", priority: "High", dueAt: "2027-01-01T00:00:00Z", overdue: true, locationName: "North" },
    ],
    unavailable: [],
    ...over,
  };
}

export const OPTIONS = {
  companies: [{ id: hex(100), name: "Acme" }],
  checklists: [{ id: hex(2), name: "Kitchen" }],
  locations: [{ id: hex(3), name: "North", companyId: hex(100) }],
  locationTags: [],
  fields: [{ id: hex(50), name: "Region", values: ["East", "West"] }],
  unavailable: [],
};

/** A fake analytics service: home, options and a layout kept per test like the real one. */
export function fakeAnalytics(options: { home?: () => Response } = {}) {
  const calls: Call[] = [];
  let layout = { visible: [...PANELS], hidden: [] as string[] };
  function handle(c: Call): Response {
    if (c.method === "GET" && c.path === "/api/analytics/home") return options.home ? options.home() : json(200, homeModel());
    if (c.method === "GET" && c.path === "/api/analytics/options") return json(200, OPTIONS);
    if (c.method === "GET" && c.path === "/api/analytics/layout") return json(200, { ...layout, available: PANELS });
    if (c.method === "PUT" && c.path === "/api/analytics/layout") {
      layout = c.body as typeof layout;
      return json(200, { ...layout, available: PANELS });
    }
    if (c.method === "POST" && c.path === "/api/analytics/layout/reset") {
      layout = { visible: [...PANELS], hidden: [] };
      return json(200, { ...layout, available: PANELS });
    }
    return json(404, { error: { code: "not_found", message: `No route ${c.method} ${c.path}`, details: null, requestId: "t" } });
  }
  const apiClient: ApiClient = {
    async fetch(path: string, init: RequestInit = {}) {
      const url = new URL(path, "https://host.test");
      const body = typeof init.body === "string" ? JSON.parse(init.body) : null;
      const call = { method: (init.method ?? "GET").toUpperCase(), path: url.pathname, query: url.searchParams, body };
      calls.push(call);
      return handle(call);
    },
  };
  return { calls, apiClient, layout: () => layout };
}
