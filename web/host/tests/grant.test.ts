import { describe, expect, it, vi } from "vitest";
import { createApiClient } from "../src/api/client";
import { createGrantCache } from "../src/api/grants";
import { json } from "./fixtures";

/** 003 T3 (FR-003-42, plan ADR-005, A3): the host fetches, caches and attaches access grants. */

const NOW = Date.parse("2026-12-19T10:00:00Z");

function grantResponse(grant: string, secondsLeft: number) {
  return json({ grant, expiresAt: new Date(NOW + secondsLeft * 1000).toISOString() });
}

function setup(responses: Response[] = []) {
  let clock = NOW;
  const calls: { url: string; headers: Headers }[] = [];
  const queue = [...responses];
  const fetchImpl = vi.fn(async (url: string, init: RequestInit = {}) => {
    calls.push({ url, headers: new Headers(init.headers) });
    return queue.shift() ?? json({ ok: true });
  });
  const grants = createGrantCache({
    baseUrl: "",
    getToken: async () => "tok",
    fetchImpl: fetchImpl as unknown as typeof fetch,
    now: () => clock,
  });
  const client = createApiClient({
    baseUrl: "",
    getToken: async () => "tok",
    getCompanyId: () => "c".repeat(32),
    grants,
    fetchImpl: fetchImpl as unknown as typeof fetch,
  });
  return { client, grants, calls, advance: (s: number) => (clock += s * 1000) };
}

describe("access grants", () => {
  it("asks the platform for a grant once and attaches it to module service calls", async () => {
    const { client, calls } = setup([grantResponse("g1", 300)]);
    await client.fetch("/api/forms/checklists");
    await client.fetch("/api/forms/checklists/1");
    expect(calls.map((c) => c.url)).toEqual([
      "/api/platform/me/access-grant?service=forms",
      "/api/forms/checklists",
      "/api/forms/checklists/1",
    ]);
    expect(calls[0]!.headers.get("Authorization")).toBe("Bearer tok");
    expect(calls[1]!.headers.get("X-Access-Grant")).toBe("g1");
    expect(calls[2]!.headers.get("X-Access-Grant")).toBe("g1");
  });

  it("never sends a grant to the platform service, and drops one a caller sets", async () => {
    const { client, calls } = setup();
    await client.fetch("/api/platform/companies", { headers: { "X-Access-Grant": "forged" } });
    expect(calls).toHaveLength(1);
    expect(calls[0]!.headers.get("X-Access-Grant")).toBeNull();
  });

  it("replaces a grant a caller sets on a module call", async () => {
    const { client, calls } = setup([grantResponse("g1", 300)]);
    await client.fetch("/api/forms/checklists", { headers: { "X-Access-Grant": "forged" } });
    expect(calls[1]!.headers.get("X-Access-Grant")).toBe("g1");
  });

  it("refreshes a grant with under a minute left", async () => {
    const { client, calls, advance } = setup([grantResponse("g1", 300), json({}), grantResponse("g2", 300)]);
    await client.fetch("/api/forms/checklists");
    advance(250);
    await client.fetch("/api/forms/checklists");
    expect(calls.map((c) => c.headers.get("X-Access-Grant"))).toEqual([null, "g1", null, "g2"]);
  });

  it("fetches a new grant and retries once when the service says it expired", async () => {
    const expired = json({ error: { code: "grant_expired", message: "expired" } }, 401);
    const { client, calls } = setup([grantResponse("g1", 300), expired, grantResponse("g2", 300)]);
    const res = await client.fetch("/api/forms/checklists");
    expect(res.status).toBe(200);
    expect(calls.map((c) => c.headers.get("X-Access-Grant"))).toEqual([null, "g1", null, "g2"]);
  });

  it("does not retry other 401s", async () => {
    const denied = json({ error: { code: "token_expired", message: "expired" } }, 401);
    const { client, calls } = setup([grantResponse("g1", 300), denied]);
    const res = await client.fetch("/api/forms/checklists");
    expect(res.status).toBe(401);
    expect(calls).toHaveLength(2);
  });

  it("keeps one grant per service and forgets them all on clear", async () => {
    const { client, grants, calls } = setup([
      grantResponse("f1", 300),
      json({}),
      grantResponse("f2", 300),
    ]);
    await client.fetch("/api/forms/checklists");
    grants.clear();
    await client.fetch("/api/forms/checklists");
    expect(calls.filter((c) => c.url.includes("access-grant"))).toHaveLength(2);
  });

  it("shares one request when several calls need a grant at once", async () => {
    const { client, calls } = setup([grantResponse("g1", 300)]);
    await Promise.all([client.fetch("/api/forms/a"), client.fetch("/api/forms/b")]);
    expect(calls.filter((c) => c.url.includes("access-grant"))).toHaveLength(1);
  });

  it("sends the call without a grant when the platform refuses one, so the service answers", async () => {
    const { client, calls } = setup([json({ error: { code: "no_grant_signer", message: "x" } }, 503)]);
    await client.fetch("/api/forms/checklists");
    expect(calls[1]!.headers.get("X-Access-Grant")).toBeNull();
  });
});
