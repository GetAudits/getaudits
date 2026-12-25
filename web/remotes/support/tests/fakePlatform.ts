import type { ApiClient } from "@getaudits/host-contract";
import type { AnnouncementOut, HelpRequestDetail, StaffCustomer, StaffMemberOut, StaffOverview, StaffPersonOut, StaffRequestDetail } from "../src/api/generated/types.gen";

export type Call = { method: string; path: string; query: URLSearchParams; body: Record<string, unknown> };

export const hex = (n: number) => n.toString(16).padStart(32, "0");
export const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
export const problem = (status: number, code: string, message: string, details: unknown = null) => json(status, { error: { code, message, details, requestId: "req-test" } });

const AT = "2027-01-06T09:30:00Z";
export const ME = "test-user";

export const asked: HelpRequestDetail = {
  id: hex(1),
  number: 1042,
  kind: "how_to",
  title: "Add a second company",
  status: "waiting",
  askedBy: "Hannah Price",
  createdAt: AT,
  updatedAt: AT,
  page: "/configuration/companies",
  messages: [
    { id: hex(11), author: "Hannah Price", fromStaff: false, body: "How do I add one?", at: AT },
    { id: hex(12), author: "Leo", fromStaff: true, body: "Open Setup, then Companies.", at: "2027-01-06T10:00:00Z" },
  ],
};

export const customer: StaffCustomer = {
  id: hex(2),
  name: "Northgate Foods",
  code: "NORTHGATE",
  plan: "Business",
  trial: false,
  expiresAt: "2027-03-14T00:00:00Z",
  people: 64,
  licences: 80,
  lastActiveAt: AT,
  openRequests: 1,
  health: "healthy",
  createdAt: "2025-03-14T00:00:00Z",
  cycle: "yearly",
  paymentState: "ok",
  paidByCard: false,
  seats: [
    { licenceType: "FULL", used: 9, limit: 10 },
    { licenceType: "LITE", used: 55, limit: 70 },
    { licenceType: "GUEST", used: 0, limit: null },
  ],
  companies: 2,
  locations: 6,
  ownerName: "Amelia Hart",
  ownerEmail: "amelia@example.com",
  plans: [
    { code: "starter", name: "Starter" },
    { code: "business", name: "Business" },
  ],
  requests: [asked],
  notes: [{ id: hex(21), author: "Noor Haddad", body: "Opening four sites in spring.", at: AT }],
  log: [{ id: hex(22), at: AT, person: "Noor Haddad", action: "plan", customerId: hex(2), customerName: "Northgate Foods", detail: "Business, 10 Full licences" }],
};

const trial: StaffCustomer = { ...customer, id: hex(3), name: "Saffron Table", code: "SAFFRON", plan: "Free trial", trial: true, health: "trial_quiet", expiresAt: "2027-01-09T00:00:00Z", requests: [], notes: [], log: [] };

const overview: StaffOverview = {
  totals: { organisations: 46, paying: 31, trials: 15, activeThisWeek: 38 },
  help: { open: 5, unanswered: 2, closedThisWeek: 17, firstAnswerMinutes: 70 },
  lookAt: [{ ...customer, health: "payment" }, trial],
  joined: [
    { month: "2026-12", count: 4 },
    { month: "2027-01", count: 1 },
  ],
};

export const request: StaffRequestDetail = {
  id: asked.id,
  customerId: customer.id,
  customerName: customer.name,
  number: 1042,
  kind: "how_to",
  title: asked.title,
  urgent: true,
  status: "open",
  askedBy: "Hannah Price",
  assigneeId: null,
  assignee: null,
  createdAt: AT,
  updatedAt: AT,
  answeredAt: null,
  page: asked.page,
  plan: "Business",
  health: "healthy",
  askedByEmail: "hannah@example.com",
  askedByRoles: ["Administrator"],
  messages: asked.messages,
  notes: [{ id: hex(31), author: "Ada Lindholm", body: "They mean a legal entity.", at: "2027-01-06T09:45:00Z" }],
};

export const person: StaffPersonOut = {
  id: hex(4),
  customerId: customer.id,
  customerName: customer.name,
  name: "Ines Matos",
  email: "ines@example.com",
  roleNames: ["Auditor"],
  licenceType: "LITE",
  state: "invited",
  isOwner: false,
  lastActiveAt: null,
  licenceExpired: false,
};

const news: AnnouncementOut[] = [
  { id: hex(5), kind: "planned", title: "Short pause on 3 January", body: "GetAudits will be away for ten minutes.", audience: "everyone", startsAt: AT, endsAt: "2027-01-09T00:00:00Z", state: "showing" },
];

const team: StaffMemberOut[] = [
  { userId: ME, name: "Noor Haddad", email: "noor@getaudits.example", role: "product_owner", active: true, lastActiveAt: AT },
  { userId: hex(6), name: "Leo Martins", email: "leo@getaudits.example", role: "support", active: true, lastActiveAt: null },
];

export type FakeOptions = { requests?: HelpRequestDetail[]; answers?: Record<string, () => Response> };

/** The platform's Help and staff routes in memory. `answers` replaces one route, by "METHOD path". */
export function fakePlatform({ requests = [asked], answers = {} }: FakeOptions = {}) {
  const calls: Call[] = [];
  const P = "/api/platform";
  const S = `${P}/staff`;
  const c = `${S}/customers/${customer.id}`;
  const page = (items: unknown[]) => ({ items, total: items.length });
  const routes: Record<string, () => unknown> = {
    [`GET ${P}/help/requests`]: () => page(requests),
    [`POST ${P}/help/requests`]: () => asked,
    [`GET ${P}/help/requests/${asked.id}`]: () => asked,
    [`POST ${P}/help/requests/${asked.id}/messages`]: () => asked,
    [`POST ${P}/help/requests/${asked.id}/close`]: () => ({ ...asked, status: "closed" }),
    [`GET ${S}/overview`]: () => overview,
    [`GET ${S}/customers`]: () => page([customer, trial]),
    [`GET ${c}`]: () => customer,
    [`GET ${S}/customers/${trial.id}`]: () => trial,
    [`PUT ${c}/plan`]: () => customer,
    [`POST ${c}/notes`]: () => customer,
    [`POST ${S}/customers/${trial.id}/trial-days`]: () => trial,
    [`GET ${S}/requests`]: () => ({ ...page([request]), unanswered: 1, mine: 0 }),
    [`GET ${c}/requests/${request.id}`]: () => request,
    [`PATCH ${c}/requests/${request.id}`]: () => request,
    [`POST ${c}/requests/${request.id}/messages`]: () => request,
    [`GET ${S}/people`]: () => ({ items: [person] }),
    [`POST ${c}/people/${person.id}/invite`]: () => person,
    [`GET ${S}/announcements`]: () => ({ items: news }),
    [`POST ${S}/announcements`]: () => news[0],
    [`PUT ${S}/announcements/${news[0]!.id}`]: () => news[0],
    [`GET ${S}/team`]: () => ({ items: team }),
    [`POST ${S}/team`]: () => ({ items: team }),
    [`PATCH ${S}/team/${hex(6)}`]: () => ({ items: team }),
    [`GET ${S}/log`]: () => page(customer.log),
  };
  const apiClient: ApiClient = {
    async fetch(input: string, init: RequestInit = {}) {
      const url = new URL(input, "https://host.test");
      const method = (init.method ?? "GET").toUpperCase();
      const text = typeof init.body === "string" ? init.body : "";
      calls.push({ method, path: url.pathname, query: url.searchParams, body: text ? (JSON.parse(text) as Record<string, unknown>) : {} });
      const key = `${method} ${url.pathname}`;
      if (answers[key]) return answers[key]();
      return routes[key] ? json(200, routes[key]()) : problem(404, "not_found", `No fake for ${key}`);
    },
  };
  return { apiClient, calls, sent: (method: string) => calls.filter((x) => x.method === method).map((x) => [x.path.replace(P, ""), x.body] as const) };
}
