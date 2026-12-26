import type { ApiClient } from "@getaudits/host-contract";
import type { InvitationOut } from "../src/api/generated/joining/types.gen";

/** The joining and platform routes this module calls, in memory. Made-up values only. */
export const ID = (n: number) => String(n).padStart(32, "0");
export const ROLES = [
  { id: ID(1), name: "Auditor", licenceType: "LITE" },
  { id: ID(2), name: "Location lead", licenceType: "FULL" },
  { id: ID(3), name: "Owner", licenceType: "FULL", isSystem: true },
];

export function invitation(over: Partial<InvitationOut> = {}): InvitationOut {
  return {
    id: ID(10), kind: "person", email: "ines@example.test", firstName: "Ines", lastName: "Sousa", state: "waiting", role: "Auditor", licenceType: "LITE",
    locationNames: ["Alfama"], message: "", invitedBy: ID(90), invitedByName: "Amelia Hart", createdAt: "2026-12-26T09:00:00Z", endsAt: "2027-01-02T09:00:00Z", sentAt: "2026-12-26T09:00:00Z", ...over,
  };
}

export type Call = { method: string; path: string; query: URLSearchParams; body: unknown };
type Refusal = { status: number; code: string; message: string; details?: unknown };

export function fakeJoining({ items = [invitation()], reasons = {}, sent = true, refuse }: { items?: InvitationOut[]; reasons?: Record<string, string>; sent?: boolean; refuse?: Record<string, Refusal> } = {}) {
  const calls: Call[] = [];
  let settings: unknown = { days: 7, remind: true, domains: [], message: "Welcome!" };
  const answer = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
  const people = (body: unknown, sending: boolean) => ({
    people: (body as { people: { email: string }[] }).people.map(({ email }, i) =>
      reasons[email] ? { email, code: "no", reason: reasons[email] } : { email, code: null, reason: null, ...(sending ? { id: ID(50 + i), sent } : {}) },
    ),
  });
  const apiClient: ApiClient = {
    fetch: async (address, init = {}) => {
      const url = new URL(String(address), "https://app.example.test");
      const method = init.method ?? "GET";
      const body = init.body ? JSON.parse(String(init.body)) : undefined;
      const path = url.pathname;
      calls.push({ method, path, query: url.searchParams, body });
      const refusal = refuse?.[path.split("/").at(-1)!];
      if (refusal) return answer({ error: { code: refusal.code, message: refusal.message, details: refusal.details } }, refusal.status);
      if (path === "/api/platform/roles") return answer({ items: ROLES.map((r) => ({ isSystem: false, ...r })), page: 1, size: 100, total: 3, totalPages: 1 });
      if (path === "/api/platform/licence-seats") return answer({ noAccessCount: 0, tiers: [{ licenceType: "LITE", available: 12, seats: 20, used: 8 }, { licenceType: "FULL", available: null, seats: null, used: 3 }] });
      if (path === "/api/platform/locations") return answer({ items: [{ id: ID(20), name: "Alfama" }, { id: ID(21), name: "Kingsway" }].filter((l) => l.name.includes(url.searchParams.get("name") ?? "")), page: 1, size: 20, total: 2, totalPages: 1 });
      if (path === "/api/joining/settings") {
        if (method === "PUT") settings = body;
        return answer(settings);
      }
      if (path.endsWith("/invitations/check")) return answer(people(body, false));
      if (path === "/api/joining/invitations" && method === "POST") return answer(people(body, true));
      if (path.endsWith("/companies") || path.endsWith("/colleagues")) return answer({ invitation: invitation({ kind: path.endsWith("s/companies") ? "company" : "staff", email: (body as { email: string }).email }), sent }, 201);
      if (method === "POST") {
        const id = path.split("/").at(-2);
        const found = items.find((i) => i.id === id)!;
        if (path.endsWith("/link")) return answer({ link: "https://app.example.test/join#made-up", endsAt: found.endsAt });
        if (path.endsWith("/withdraw")) return answer({ ...found, state: "withdrawn" });
        return answer({ invitation: found, sent });
      }
      const state = url.searchParams.get("state");
      const shown = items.filter((i) => (!state || i.state === state) && i.email.includes(url.searchParams.get("q") ?? ""));
      const counts: Record<string, number> = {};
      for (const i of items) counts[i.state] = (counts[i.state] ?? 0) + 1;
      return answer({ items: shown, page: 1, size: 20, total: shown.length, totalPages: 1, counts });
    },
  };
  return { apiClient, calls, sentTo: (end: string) => calls.filter((c) => c.method !== "GET" && c.path.endsWith(end)) };
}
