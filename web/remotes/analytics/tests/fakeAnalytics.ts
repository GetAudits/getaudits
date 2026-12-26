import type { ApiClient } from "@getaudits/host-contract";

export type Call = { method: string; path: string; query: URLSearchParams; body: unknown };

export const hex = (n: number) => n.toString(16).padStart(32, "0");
export const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

export const PANELS = [
  "score_trend",
  "locations_attention",
  "my_actions",
  "my_upcoming",
  "top_failures",
  "checklist_scores",
  "score_summary",
  "audits_summary",
  "start",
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

/** 015 T3: the Brief, with one item in each list unless `over` says otherwise. */
export function briefModel(over: Record<string, unknown> = {}) {
  const home = homeModel();
  return {
    period: home.period,
    previousPeriod: home.previousPeriod,
    actions: { items: home.myActions, total: 1 },
    drafts: {
      items: [
        { auditId: hex(40), reportNo: "AUD-000040", locationName: "North", checklistName: "Kitchen", timeZone: "Asia/Kolkata", startedAt: "2027-01-05T04:00:00Z", updatedAt: "2027-01-06T05:00:00Z", reopened: true },
      ],
      total: 1,
    },
    upcoming: { items: home.myUpcoming, total: 1 },
    position: { averageScore: 82.5, previousAverage: 80, change: 2.5, completed: 10, attention: { locationId: hex(3), locationName: "North", averageScore: 60, audits: 2 } },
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
  auditors: [
    { id: hex(5), name: "Asha" },
    { id: hex(6), name: "Ben" },
  ],
  assignees: [
    { id: hex(20), name: "Uma" },
    { id: hex(21), name: "Vik" },
  ],
  priorities: ["High", "Low"],
};


export const QUESTIONS = {
  items: [
    { checklistId: hex(1), checklistName: "Kitchen", questionId: "q1", questionText: "Floor clean?", sectionTitle: "Hygiene", answered: 4, failed: 3, failureRate: 75, averageScore: 2.5, comments: 2 },
    { checklistId: hex(1), checklistName: "Kitchen", questionId: "q2", questionText: "Fridge below 5 C?", sectionTitle: "Food", answered: 4, failed: 0, failureRate: 0, averageScore: null, comments: 0 },
  ],
  total: 2,
  totalPages: 1,
  page: 1,
  size: 20,
};

export const QUESTION = {
  checklistId: hex(1),
  checklistName: "Kitchen",
  questionId: "q1",
  questionText: "Floor clean?",
  sectionTitle: "Hygiene",
  answered: 4,
  failed: 3,
  notApplicable: 0,
  failureRate: 75,
  averageScore: 2.5,
  distribution: [
    { label: "No", count: 3, share: 75 },
    { label: "Yes", count: 1, share: 25 },
  ],
  comments: {
    items: [{ auditId: hex(9), reportNo: "AUD-9", locationName: "North", auditDate: "2027-01-05", comment: "Spill near the door" }],
    total: 1,
    totalPages: 1,
    page: 1,
    size: 20,
  },
};

const figures = (completed: number, avg: number | null) => ({
  completed,
  averageScore: avg,
  lowestScore: avg === null ? null : avg - 10,
  highestScore: avg === null ? null : avg + 5,
  failedAnswers: 2,
  above90: 1,
  from70To89: completed - 1,
  below70: 0,
  inProgress: null,
});

export const SUMMARY = {
  groupBy: "location",
  items: [
    { id: hex(3), name: "North", ...figures(3, 85) },
    { id: hex(4), name: "South", ...figures(2, 75) },
  ],
  total: figures(5, 81),
};

export const TRENDS = {
  interval: "month",
  periods: ["2026-12-01", "2027-01-01"],
  series: [
    { label: "Yes", counts: [5, 7] },
    { label: "No", counts: [2, 1] },
  ],
  chart: [
    { label: "Yes", counts: [5, 7] },
    { label: "No", counts: [2, 1] },
  ],
  truncated: false,
};

export const PERFORMANCE = {
  groupBy: "location",
  period: { dateFrom: "2026-12-08", dateTo: "2027-01-06" },
  previousPeriod: { dateFrom: "2026-11-08", dateTo: "2026-12-07" },
  items: [
    { id: hex(3), name: "North", current: { completed: 3, averageScore: 85, failedAnswers: 2 }, previous: { completed: 2, averageScore: 80, failedAnswers: 4 }, completedChange: 1, averageChange: 5, failedChange: -2, direction: "up" },
    { id: hex(4), name: "South", current: { completed: 1, averageScore: 70, failedAnswers: 3 }, previous: { completed: 0, averageScore: null, failedAnswers: 0 }, completedChange: 1, averageChange: null, failedChange: 3, direction: null },
  ],
};

export const AUDITORS = {
  items: [
    { auditorId: hex(5), auditorName: "Asha", completed: 4, averageScore: 88, averageFailed: 0.5, averageDurationMinutes: 65, onScheduledDayShare: 75 },
    { auditorId: hex(6), auditorName: "Ben", completed: 2, averageScore: 70, averageFailed: 2, averageDurationMinutes: 30, onScheduledDayShare: null },
  ],
};

export const SUMMARY_CSV = "\ufeffLocation,Audits completed\r\nNorth,3\r\n";


export const ACTION_PLAN = {
  counts: { open: 1, inProgress: 0, submitted: 0, overdue: 1, rejected: 0, closed: 1, averageDaysToClose: 2.5 },
  items: [
    { actionId: hex(30), number: "ACT-1", title: "Clean the floor", locationName: "North", auditId: hex(9), reportNo: "AUD-9", auditDate: "2027-01-04", status: "open", assignees: ["Uma"], priority: "High", dueAt: "2027-01-05T12:00:00Z", timeZone: "UTC", delayedBy: 1, requestedDueAt: null },
    { actionId: hex(31), number: "ACT-2", title: "Fix the door", locationName: "North", auditId: null, reportNo: null, auditDate: null, status: "closed", assignees: ["Vik"], priority: "Low", dueAt: null, timeZone: null, delayedBy: null, requestedDueAt: null },
  ],
  total: 2,
  totalPages: 1,
  page: 1,
  size: 25,
};

const count = (id: string | null, label: string | null, n: number) => ({ id, label, count: n });

export const INCIDENTS = {
  byCategory: [count("fire", "Fire", 2), count("slip", "Slip", 1)],
  bySeverity: [count("high", "High", 1), count("low", "Low", 2)],
  byClassification: [count(null, null, 3)],
  byLocation: [count(hex(3), "North", 3)],
  items: [
    { auditId: hex(40), reportNo: "INC-1", auditDate: "2027-01-03", locationName: "North", checklistName: "Incident", category: "Fire", severity: "High", classification: null, reporter: "Asha", status: "submitted" },
    { auditId: hex(41), reportNo: "INC-2", auditDate: "2027-01-02", locationName: "North", checklistName: "Incident", category: "Fire", severity: "Low", classification: null, reporter: "Asha", status: "submitted" },
    { auditId: hex(42), reportNo: "INC-3", auditDate: "2027-01-01", locationName: "North", checklistName: "Incident", category: "Slip", severity: "Low", classification: null, reporter: "Ben", status: "submitted" },
  ],
  total: 3,
  totalPages: 1,
  page: 1,
  size: 25,
};

export const INCIDENT_SUMMARY = {
  groupBy: "company",
  items: [{ id: hex(100), name: "Acme", total: 3, byCategory: [count("fire", "Fire", 2), count("slip", "Slip", 1)], bySeverity: [count("low", "Low", 2)] }],
};

/** A fake analytics service: home, options and a layout kept per test like the real one. */

// 007 T20 part 2: smart and dynamic search, export, insights and settings.
export const AUDIT_HITS = [
  { auditId: hex(30), reportNo: "R-0030", checklistName: "Food safety", locationName: "North", auditDate: "2027-01-04", auditorName: "Asha", score: 55, status: "submitted" },
];
export const PICKS = {
  sections: [
    { id: "s1", title: "Kitchen", questions: [{ id: "q1", text: "Fridge below 5 C?" }] },
    { id: "s2", title: "Store", questions: [{ id: "q2", text: "Floor clean?" }] },
  ],
};
export const ANSWER_HITS = [
  { auditId: hex(30), questionId: "q1", reportNo: "R-0030", locationName: "North", auditDate: "2027-01-04", sectionTitle: "Kitchen", questionText: "Fridge below 5 C?", answer: "No", comment: "Seal broken" },
];
export const EXPORT_VIEW = {
  type: "audits",
  columns: [
    { key: "reportNo", label: "Report number" },
    { key: "score", label: "Score (%)" },
  ],
  rows: [{ reportNo: "R-0030", score: 55 }],
  total: 1,
};
export const SCHEDULE_INSIGHTS = {
  totals: { planned: 10, completedOnTime: 6, completedLate: 1, missed: 2, skipped: 1, completionRate: 70 },
  byLocation: [{ id: hex(40), name: "North", planned: 10, completedOnTime: 6, completedLate: 1, missed: 2, skipped: 1, completionRate: 70 }],
  byChecklist: [],
  mostMissed: [{ id: hex(40), name: "North", planned: 10, completedOnTime: 6, completedLate: 1, missed: 2, skipped: 1, completionRate: 70 }],
};
export const AUDIT_INSIGHTS = {
  weekly: [{ week: "2027-01-04", completed: 3, averageScore: 81.5 }],
  byCompany: [{ id: hex(41), name: "Acme", completed: 3, averageScore: 81.5 }],
  byChecklist: [],
  bands: { above90: 1, from70To89: 1, below70: 1 },
  failedShare: 33.3,
  inProgress: null,
};
export const ACTION_INSIGHTS = {
  weekly: [{ week: "2027-01-04", raised: 4, closed: 2 }],
  byPriority: [{ priority: "High", open: 2, overdue: 1, averageDaysToClose: 3.5 }],
  repeat: 1,
  topLocations: [{ locationId: hex(40), name: "North", open: 2 }],
};
export const LOCATION_INSIGHTS = {
  items: [{ locationId: hex(42), name: "South", audited: false, completed: 0, averageScore: null, lastAuditDate: null, openActions: null, missedOccurrences: 1 }],
  unavailable: ["actions"],
};

const REGION = { id: hex(60), name: "North region" };
const FIG = (averageScore: number | null, failureRate: number | null, onTimeClosure: number | null) => ({ averageScore, failureRate, onTimeClosure });

export const MANAGERS = {
  items: [
    { managerId: hex(70), managerName: "Meg", region: REGION, teamSize: 2, audits: 2, averageScore: 70, overdueActions: 1, repeatFailures: 2 },
    { managerId: hex(71), managerName: "Max", region: null, teamSize: 1, audits: 2, averageScore: 65, overdueActions: 0, repeatFailures: 0 },
  ],
};
export const MANAGER_LOCATIONS = {
  managerId: hex(70),
  managerName: "Meg",
  items: [{ locationId: hex(3), locationName: "North", audits: 2, averageScore: 70, overdueActions: 1, repeatFailures: 2 }],
};
export const CONTRACTS = {
  items: [
    { organisation: "fixit.example", assigned: 2, closedOnTime: 0, overdue: 1, averageDaysToClose: 2 },
    { organisation: "acme-contractors.example", assigned: 1, closedOnTime: 0, overdue: 1, averageDaysToClose: null },
  ],
};
export const BENCHMARKING = {
  tenant: FIG(67.5, 40, 50),
  total: 1,
  items: [
    {
      locationId: hex(3),
      locationName: "North",
      region: REGION,
      audits: 2,
      figures: FIG(70, 50, 50),
      tenantDifference: FIG(2.5, 10, 0),
      regionFigures: FIG(80, 37.5, 50),
      regionDifference: FIG(-10, 12.5, 0),
    },
  ],
};

const GAP_CHECKS = [
  ["locations_without_assignee", "Locations with no assignee rule"],
  ["checklists_without_configuration", "Checklists with failing choices but no action configuration"],
  ["checklists_not_scheduled", "Published checklists not scheduled anywhere"],
  ["schedules_without_assignees", "Schedules with no assignees"],
  ["users_without_role", "Users with no role"],
] as const;

export function healthModel(ran: boolean) {
  return {
    ranAt: ran ? "2027-01-06T12:00:00Z" : null,
    checks: GAP_CHECKS.map(([key, title]) => {
      if (!ran) return { key, title, status: "not_run", found: 0, items: [], message: null, ranAt: null, ranBy: null };
      const base = { key, title, ranAt: "2027-01-06T12:00:00Z", ranBy: "Ada Lovelace", message: null };
      if (key === "locations_without_assignee")
        return { ...base, status: "attention", found: 51, items: [{ id: hex(4), name: "South", fixPath: "/actions/assignees" }] };
      if (key === "schedules_without_assignees")
        return { ...base, status: "unavailable", found: 0, items: [], message: "The schedules service cannot be reached." };
      return { ...base, status: "ok", found: 0, items: [] };
    }),
  };
}

/** 010 T12: the copilot service's AI insights for the management view. */
export function insightsAnswer(refreshed: boolean, refreshesLeft: number) {
  return {
    insight: {
      day: "2027-01-06",
      createdAt: "2027-01-06T12:00:00Z",
      label: "AI draft. Check it before you rely on it.",
      observations: [
        {
          text: refreshed ? "North's average score is the lowest this period." : "North has the lowest average score.",
          figures: "North 62%, South 88%",
          label: "Audit results by location, 2026-12-08 to 2027-01-06",
          link: "/analytics/summary?groupBy=location&from=2026-12-08&to=2027-01-06",
        },
        {
          text: "Three corrective actions are overdue.",
          figures: "7 open, 3 overdue",
          label: "Actions, 2026-12-08 to 2027-01-06",
          link: "/analytics/insights/actions?from=2026-12-08&to=2027-01-06",
        },
      ],
    },
    refreshesLeft,
    note: null,
  };
}

export function fakeAnalytics(options: { home?: () => Response; brief?: () => Response; options?: Record<string, unknown>; refreshesLeft?: number; questions?: number } = {}) {
  const calls: Call[] = [];
  let health = healthModel(false);
  let layout = { visible: [...PANELS], hidden: [] as string[] };
  const reminded = new Set<string>();
  let refreshesLeft = options.refreshesLeft ?? 5;
  let settings: { includeInProgress: boolean; updatedAt: string | null; updatedBy: string | null } = { includeInProgress: false, updatedAt: null, updatedBy: null };
  function handle(c: Call): Response {
    if (c.method === "GET" && c.path === "/api/analytics/home") return options.home ? options.home() : json(200, homeModel());
    if (c.method === "GET" && c.path === "/api/analytics/brief") return options.brief ? options.brief() : json(200, briefModel());
    if (c.method === "GET" && c.path === "/api/analytics/options") return json(200, { ...OPTIONS, ...(options.options ?? {}) });
    if (c.method === "GET" && c.path === "/api/analytics/layout") return json(200, { ...layout, available: PANELS });
    if (c.method === "PUT" && c.path === "/api/analytics/layout") {
      layout = c.body as typeof layout;
      return json(200, { ...layout, available: PANELS });
    }
    if (c.method === "POST" && c.path === "/api/analytics/layout/reset") {
      layout = { visible: [...PANELS], hidden: [] };
      return json(200, { ...layout, available: PANELS });
    }
    if (c.method === "GET" && c.path === "/api/analytics/dashboard/questions") {
      return json(200, { ...QUESTIONS, ...(options.questions ? { total: options.questions, size: Number(c.query.get("size")) } : {}) });
    }
    if (c.method === "GET" && c.path === `/api/analytics/dashboard/questions/${hex(1)}/q1`) return json(200, QUESTION);
    if (c.method === "GET" && c.path === "/api/analytics/summary") return json(200, { ...SUMMARY, groupBy: c.query.get("groupBy") ?? "location" });
    if (c.method === "GET" && c.path === "/api/analytics/summary/csv") return new Response(SUMMARY_CSV, { status: 200, headers: { "Content-Type": "text/csv" } });
    if (c.method === "GET" && c.path === "/api/analytics/trends") return json(200, { ...TRENDS, interval: c.query.get("interval") ?? "month" });
    if (c.method === "GET" && c.path === "/api/analytics/performance") return json(200, PERFORMANCE);
    if (c.method === "GET" && c.path === "/api/analytics/performance/auditors") {
      const chosen = c.query.getAll("auditor");
      return json(200, { items: chosen.length ? AUDITORS.items.filter((a) => chosen.includes(a.auditorId)) : AUDITORS.items });
    }
    if (c.method === "GET" && c.path === "/api/analytics/actions") return json(200, ACTION_PLAN);
    if (c.method === "POST" && c.path.startsWith("/api/actions/actions/") && c.path.endsWith("/remind")) {
      const id = c.path.split("/")[4] ?? "";
      if (reminded.has(id)) return json(429, { error: { code: "reminder_too_soon", message: "A reminder was sent less than an hour ago", details: null, requestId: "t" } });
      reminded.add(id);
      return new Response(null, { status: 204 });
    }
    if (c.method === "GET" && c.path === "/api/analytics/incidents") {
      const category = c.query.get("category");
      const items = category ? INCIDENTS.items.filter((i) => i.category?.toLowerCase() === category) : INCIDENTS.items;
      return json(200, { ...INCIDENTS, items, total: items.length });
    }
    if (c.method === "GET" && c.path === "/api/analytics/incidents/summary") return json(200, { ...INCIDENT_SUMMARY, groupBy: c.query.get("groupBy") ?? "company" });
      if (c.method === "POST" && c.path === "/api/analytics/search/audits") {
      const conditions = (c.body as { conditions?: unknown[] } | null)?.conditions ?? [];
      const items = conditions.length ? AUDIT_HITS : [];
      return json(200, { items, total: items.length, totalPages: 1, page: 1, size: 25 });
    }
    if (c.method === "GET" && c.path === "/api/analytics/search/answers/questions") return json(200, PICKS);
    if (c.method === "GET" && c.path === "/api/analytics/search/answers") return json(200, { items: ANSWER_HITS, total: 1, totalPages: 1, page: 1, size: 25 });
    if (c.method === "GET" && c.path === "/api/analytics/export") return json(200, { ...EXPORT_VIEW, type: c.query.get("type") ?? "audits" });
    if (c.method === "GET" && c.path === "/api/analytics/export/csv") {
      if (c.query.get("type") === "answers") {
        return json(422, { error: { code: "export_too_large", message: "An export holds at most 50,000 rows and this filter has 60,000. Narrow the filter.", details: null, requestId: "t" } });
      }
      return new Response("\uFEFFReport number,Score (%)\r\nR-0030,55\r\n", { status: 200, headers: { "Content-Type": "text/csv" } });
    }
    if (c.method === "GET" && c.path === "/api/analytics/insights/schedules") return json(200, SCHEDULE_INSIGHTS);
    if (c.method === "GET" && c.path === "/api/analytics/insights/audits") return json(200, AUDIT_INSIGHTS);
    if (c.method === "GET" && c.path === "/api/analytics/insights/actions") return json(200, ACTION_INSIGHTS);
    if (c.method === "GET" && c.path === "/api/analytics/insights/locations") return json(200, LOCATION_INSIGHTS);
    if (c.method === "GET" && c.path === "/api/analytics/settings") return json(200, settings);
    if (c.method === "PUT" && c.path === "/api/analytics/settings") {
      settings = { includeInProgress: Boolean((c.body as { includeInProgress?: boolean }).includeInProgress), updatedAt: "2027-01-06T12:00:00Z", updatedBy: hex(1) };
      return json(200, settings);
    }
    if (c.method === "GET" && c.path === "/api/analytics/management/managers") return json(200, MANAGERS);
    if (c.method === "GET" && c.path === `/api/analytics/management/managers/${hex(70)}/locations`) return json(200, MANAGER_LOCATIONS);
    if (c.method === "GET" && c.path === "/api/analytics/management/contracts") return json(200, CONTRACTS);
    if (c.method === "GET" && c.path === "/api/analytics/management/benchmarking") return json(200, BENCHMARKING);
    if (c.method === "POST" && c.path === "/api/copilot/insights") {
      const refresh = (c.body as { refresh?: boolean }).refresh === true;
      if (refresh && refreshesLeft === 0) {
        return json(429, { error: { code: "ai_insights_refresh_limit", message: "Insights can be refreshed 5 times a day for your organisation. Try again tomorrow.", details: null, requestId: "t" } });
      }
      if (refresh) refreshesLeft -= 1;
      return json(200, insightsAnswer(refresh, refreshesLeft));
    }
    if (c.method === "GET" && c.path === "/api/analytics/configuration-health") return json(200, health);
    if (c.method === "POST" && c.path === "/api/analytics/configuration-health/run") {
      health = healthModel(true);
      return json(200, health);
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
  return { calls, apiClient, layout: () => layout, settings: () => settings };
}
