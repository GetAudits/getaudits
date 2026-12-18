import type { ApiClient } from "@getaudits/host-contract";
import { describe, expect, it, vi } from "vitest";
import { HOST_ORIGIN, createPlatformClient, hostFetch } from "../src/api/client";
import {
  archiveCompanyApiPlatformCompaniesCompanyIdArchivePost,
  createCompanyApiPlatformCompaniesPost,
  listCompaniesApiPlatformCompaniesGet,
} from "../src/api/generated";

function fakeApiClient(body: unknown = { items: [], total: 0, totalPages: 0, page: 1, size: 20 }, status = 200) {
  const fetch = vi.fn<ApiClient["fetch"]>(async () =>
    new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }),
  );
  return { fetch };
}

describe("platform client adapter", () => {
  it("sends generated GET calls through the host with path and query only", async () => {
    const api = fakeApiClient();
    const client = createPlatformClient(api);
    const { data } = await listCompaniesApiPlatformCompaniesGet({ client, query: { page: 2, size: 50, search: "north" } });
    expect(data).toEqual({ items: [], total: 0, totalPages: 0, page: 1, size: 20 });
    const [path, init] = api.fetch.mock.calls[0]!;
    expect(path).toBe("/api/platform/companies?page=2&size=50&search=north");
    expect(init?.method).toBe("GET");
    expect(init?.body).toBeUndefined();
  });

  it("sends a JSON body for POST and fills path parameters", async () => {
    const api = fakeApiClient({ id: "a".repeat(32) }, 201);
    const client = createPlatformClient(api);
    await createCompanyApiPlatformCompaniesPost({ client, body: { name: "North Ltd" } as never });
    const [path, init] = api.fetch.mock.calls[0]!;
    expect(path).toBe("/api/platform/companies");
    expect(init?.method).toBe("POST");
    expect(JSON.parse(String(init?.body))).toEqual({ name: "North Ltd" });
    expect(new Headers(init?.headers).get("Content-Type")).toContain("application/json");

    await archiveCompanyApiPlatformCompaniesCompanyIdArchivePost({ client, path: { company_id: "b".repeat(32) } });
    expect(api.fetch.mock.calls[1]![0]).toBe(`/api/platform/companies/${"b".repeat(32)}/archive`);
  });

  it("returns the shared error shape on failure", async () => {
    const api = fakeApiClient({ error: { code: "out_of_scope", message: "No", details: null, requestId: "r" } }, 403);
    const { error, response } = await listCompaniesApiPlatformCompaniesGet({ client: createPlatformClient(api) });
    expect(response?.status).toBe(403);
    expect(error).toMatchObject({ error: { code: "out_of_scope" } });
  });

  it("never sends a request to another origin", async () => {
    const api = fakeApiClient();
    await expect(hostFetch(api)("https://elsewhere.example/api/platform/companies")).rejects.toThrow(/only calls/);
    await expect(hostFetch(api)(`${HOST_ORIGIN}/api/platform/me`)).resolves.toBeInstanceOf(Response);
    expect(api.fetch).toHaveBeenCalledTimes(1);
  });
});
