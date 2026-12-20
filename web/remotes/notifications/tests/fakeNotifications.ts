import type { ApiClient } from "@getaudits/host-contract";

export type Call = { method: string; path: string; query: URLSearchParams; body: Record<string, unknown> };

export const hex = (n: number) => n.toString(16).padStart(32, "0");
export const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
export const problem = (status: number, code: string, message: string, details: unknown = null) =>
  json(status, { error: { code, message, details, requestId: "req-test" } });

const NOW = "2027-01-06T09:30:00Z";
const N = "/api/notifications";

export const PICKS = {
  companies: [{ id: hex(1), name: "Company One", code: "C1" }],
  locations: [{ id: hex(2), name: "Site One", code: "S-1", companyId: hex(1), companyName: "Company One" }],
  users: [
    { id: hex(3), name: "Ada Lovelace", email: "ada@example.test", tags: [] },
    { id: hex(4), name: "Grace Hopper", email: null, tags: [] },
  ],
  roles: [{ id: hex(5), name: "Area manager" }],
  levels: [{ id: hex(6), name: "Area" }],
  departments: [{ id: hex(7), name: "Kitchen" }],
};

export const CHECKLIST = { checklistId: hex(8), versionId: hex(9), name: "Fire safety", number: 1, publishedAt: NOW, departmentIds: [], tagIds: [], maxScore: 3, questionCount: 2, sectionCount: 1 };

export const QUESTION = hex(10);
export const VERSION = {
  ...CHECKLIST,
  content: {
    scoring: true,
    pages: [
      {
        id: hex(11),
        title: "",
        sections: [
          {
            id: hex(12),
            title: "Doors",
            questions: [
              { id: QUESTION, type: "single-choice", text: "Is the fire door shut?", options: [{ id: hex(13), label: "No", failed: true }] },
              { id: hex(14), type: "text", text: "Notes" },
            ],
            subsections: [],
          },
        ],
      },
    ],
  },
};

export function template(n: number, over: Record<string, unknown> = {}) {
  return { id: hex(100 + n), name: `Template ${n}`, subject: "Audit {{report_number}}", body: "Hello {{location}}", defaultKey: null, archived: false, version: 1, createdAt: NOW, updatedAt: NOW, ...over };
}

const recipients = { users: [hex(3)], roles: [], hierarchyLevel: null, emails: [] };

export function rule(n: number, over: Record<string, unknown> = {}) {
  return { id: hex(200 + n), name: `Rule ${n}`, active: true, archived: false, templateId: hex(101), templateName: "Template 1", checklistIds: [], locationIds: [], recipients, version: 1, createdAt: NOW, updatedAt: NOW, ...over };
}

export function custom(n: number, over: Record<string, unknown> = {}) {
  return {
    id: hex(300 + n),
    name: `Custom ${n}`,
    feature: "audits",
    trigger: { type: "score_below", value: 60, days: null, questionIds: [] },
    scope: { companyIds: [], locationIds: [], checklistIds: [], departmentIds: [] },
    recipients,
    channels: ["in_app"],
    enabled: true,
    escalation: null,
    archived: false,
    version: 2,
    createdAt: NOW,
    updatedAt: NOW,
    ...over,
  };
}

export function broadcast(n: number, over: Record<string, unknown> = {}) {
  return {
    id: hex(400 + n),
    message: `Maintenance ${n}`,
    startsAt: "2027-01-06T09:00:00Z",
    endsAt: "2027-01-07T09:00:00Z",
    frequency: "once",
    audience: { roles: [], locationIds: [] },
    status: "active",
    archived: false,
    acknowledged: 3,
    audienceSize: 4,
    acknowledgedPercent: 75,
    createdAt: NOW,
    updatedAt: NOW,
    ...over,
  };
}

export function item(n: number, over: Record<string, unknown> = {}) {
  return { id: hex(500 + n), key: "action_assigned", title: `Action ${n} assigned to you`, body: "Fix the door", link: `/actions/${hex(600 + n)}`, read: false, createdAt: NOW, ...over };
}

export const SYSTEM = [
  { key: "action_assigned", name: "Action assigned", feature: "actions", when: "When an action is assigned to someone", channels: ["in_app", "email"], enabled: true, userControlled: true },
  { key: "schedule_missed", name: "Schedule missed", feature: "schedules", when: "When a scheduled audit is missed", channels: ["email"], enabled: false, userControlled: false },
];

export type Handler = (call: Call) => Response | undefined;

export type FakeOptions = {
  items?: ReturnType<typeof item>[];
  templates?: ReturnType<typeof template>[];
  rules?: ReturnType<typeof rule>[];
  customs?: ReturnType<typeof custom>[];
  broadcasts?: ReturnType<typeof broadcast>[];
  /** Answers before the built-in routes; return undefined to fall through. */
  override?: Handler;
};

/** An in-memory notifications, platform and forms API behind the host client, recording calls. */
export function fakeNotifications(options: FakeOptions = {}) {
  const calls: Call[] = [];
  const items = [...(options.items ?? [])];
  const templates = [...(options.templates ?? [template(1, { defaultKey: "completion", name: "Completion notice" })])];
  const rules = [...(options.rules ?? [])];
  const customs = [...(options.customs ?? [])];
  const broadcasts = [...(options.broadcasts ?? [])];
  const system = SYSTEM.map((s) => ({ ...s }));
  const prefs = [{ key: "action_assigned", name: "Action assigned", feature: "actions", when: "When an action is assigned to someone", on: true }];

  const archivedOf = (q: URLSearchParams) => q.get("archived") === "true";

  function route(c: Call): Response {
    const p = c.path;
    if (p === "/api/platform/notification-picks") return json(200, PICKS);
    if (p === "/api/forms/published") return json(200, { items: [CHECKLIST], page: 1, size: 100, total: 1, totalPages: 1 });
    if (p === `/api/forms/versions/${CHECKLIST.versionId}`) return json(200, VERSION);
    if (p === `${N}/me/notifications` && c.method === "GET") {
      const shown = items.filter((i) => c.query.get("unread") !== "true" || !i.read);
      return json(200, { items: shown, page: 1, size: 25, total: shown.length, totalPages: 1 });
    }
    if (p === `${N}/me/notifications/read-all`) {
      const n = items.filter((i) => !i.read).length;
      items.forEach((i) => (i.read = true));
      return json(200, { updated: n });
    }
    const read = p.match(/^\/api\/notifications\/me\/notifications\/([0-9a-f]{32})\/read$/);
    if (read) {
      const found = items.find((i) => i.id === read[1]);
      if (found) found.read = true;
      return new Response(null, { status: 204 });
    }
    if (p === `${N}/me/preferences`) return json(200, { items: prefs });
    const pref = p.match(/^\/api\/notifications\/me\/preferences\/(\w+)$/);
    if (pref) {
      const found = prefs.find((x) => x.key === pref[1])!;
      found.on = Boolean(c.body.on);
      return json(200, found);
    }
    if (p === `${N}/system-notifications`) return json(200, { items: system });
    const sys = p.match(/^\/api\/notifications\/system-notifications\/(\w+)$/);
    if (sys) {
      const found = system.find((s) => s.key === sys[1])!;
      Object.assign(found, c.body);
      return json(200, found);
    }
    if (p === `${N}/templates/placeholders`) return json(200, { items: [{ key: "location", label: "Location" }, { key: "score", label: "Score" }] });
    if (p === `${N}/templates/preview`) return json(200, { subject: String(c.body.subject).replace("{{report_number}}", "AUD-000001"), html: "<p>Hello Site One</p>", text: "Hello Site One" });
    for (const [base, list, make] of [
      ["templates", templates, template],
      ["distribution-rules", rules, rule],
      ["custom-notifications", customs, custom],
      ["broadcasts", broadcasts, broadcast],
    ] as const) {
      const all = list as { id: string; archived: boolean; version?: number }[];
      if (p === `${N}/${base}` && c.method === "GET") return json(200, { items: all.filter((x) => x.archived === archivedOf(c.query)) });
      if (p === `${N}/${base}` && c.method === "POST") {
        const made = { ...(make as (n: number) => { id: string; archived: boolean })(all.length + 50), ...c.body };
        all.push(made);
        return json(201, made);
      }
      const one = p.match(new RegExp(`^/api/notifications/${base}/([0-9a-f]{32})(/archive|/restore)?$`));
      if (one) {
        const found = all.find((x) => x.id === one[1]);
        if (!found) return problem(404, "not_found", "Not found");
        if (one[2] === "/archive") found.archived = true;
        else if (one[2] === "/restore") found.archived = false;
        else Object.assign(found, c.body, { version: (found.version ?? 1) + 1 });
        return json(200, found);
      }
    }
    if (p === `${N}/channels`) return json(200, { items: [{ channel: "in_app", enabled: true, notifications: 11 }, { channel: "email", enabled: false, notifications: 4 }] });
    if (p === `${N}/deliveries`) {
      return json(200, {
        items: [{ id: hex(700), createdAt: NOW, feature: "actions", key: "action_assigned", name: "Action assigned", recipient: "ada@example.test", recipientName: "Ada Lovelace", userId: hex(3), channel: "email", status: "bounced", reason: "Mailbox full" }],
        page: 1,
        size: 25,
        total: 1,
        totalPages: 1,
      });
    }
    if (p === `${N}/deliveries/export`) return new Response("time,notification\n", { status: 200, headers: { "Content-Type": "text/csv" } });
    return problem(404, "not_found", `No fake for ${c.method} ${p}`);
  }

  const apiClient: ApiClient = {
    async fetch(path, init = {}) {
      const url = new URL(path, "https://host.test");
      const text = typeof init.body === "string" ? init.body : "";
      const call: Call = { method: (init.method ?? "GET").toUpperCase(), path: url.pathname, query: url.searchParams, body: text ? (JSON.parse(text) as Record<string, unknown>) : {} };
      calls.push(call);
      return options.override?.(call) ?? route(call);
    },
  };

  return {
    apiClient,
    calls,
    items,
    rules,
    customs,
    lastBody(method: string, path: string) {
      return [...calls].reverse().find((c) => c.method === method && c.path === path)?.body;
    },
    called(method: string, path: string) {
      return calls.filter((c) => c.method === method && c.path === path);
    },
  };
}
