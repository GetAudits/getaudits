import { describe, expect, it, vi } from "vitest";
import { createApiClient, readApiError } from "../src/api/client";
import { json } from "./fixtures";

function setup(token: string | null = "tok", companyId: string | null = "a".repeat(32)) {
  const fetchImpl = vi.fn(async () => json({ ok: true }));
  const onUnauthorized = vi.fn();
  const client = createApiClient({
    baseUrl: "https://api.example.test",
    getToken: async () => token,
    getCompanyId: () => companyId,
    onUnauthorized,
    fetchImpl,
  });
  const sent = () => {
    const [url, init] = fetchImpl.mock.calls.at(-1) as unknown as [string, RequestInit];
    return { url, headers: new Headers(init.headers), init };
  };
  return { client, fetchImpl, onUnauthorized, sent };
}

describe("ApiClient", () => {
  it("adds the token, X-Company-Id and Accept", async () => {
    const { client, sent } = setup();
    await client.fetch("/api/platform/companies?page=1", { method: "GET" });
    const { url, headers } = sent();
    expect(url).toBe("https://api.example.test/api/platform/companies?page=1");
    expect(headers.get("Authorization")).toBe("Bearer tok");
    expect(headers.get("X-Company-Id")).toBe("a".repeat(32));
    expect(headers.get("Accept")).toBe("application/json");
  });

  it("the host decides the company and token, not the caller", async () => {
    const { client, sent } = setup(null, null);
    await client.fetch("/api/platform/me", {
      headers: { "X-Company-Id": "z".repeat(32), Authorization: "Bearer stolen" },
    });
    expect(sent().headers.get("X-Company-Id")).toBeNull();
    expect(sent().headers.get("Authorization")).toBeNull();
  });

  it("refuses paths outside the GetAudits API so the token never leaves", async () => {
    const { client, fetchImpl } = setup();
    await expect(client.fetch("https://evil.example/steal")).rejects.toThrow(/\/api\//);
    await expect(client.fetch("//evil.example/api/x")).rejects.toThrow();
    expect(fetchImpl).not.toHaveBeenCalled();
  });

  it("reports a 401", async () => {
    const { client, fetchImpl, onUnauthorized } = setup();
    fetchImpl.mockResolvedValueOnce(json({ error: { code: "invalid_token", message: "x" } }, 401));
    const res = await client.fetch("/api/platform/me");
    expect(res.status).toBe(401);
    expect(onUnauthorized).toHaveBeenCalledTimes(1);
  });

  it("reads the shared error shape and falls back for other bodies", async () => {
    const body = { error: { code: "out_of_scope", message: "Not in scope", details: null, requestId: "r1" } };
    expect(await readApiError(json(body, 403))).toEqual({
      code: "out_of_scope",
      message: "Not in scope",
      requestId: "r1",
    });
    expect((await readApiError(new Response("oops", { status: 502 }))).code).toBe("http_502");
  });
});
