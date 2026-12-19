import type { ApiClient } from "@getaudits/host-contract";
import { describe, expect, it, vi } from "vitest";
import { HOST_ORIGIN, hostFetch } from "../src/api/client";

function fakeApiClient() {
  const fetch = vi.fn<ApiClient["fetch"]>(async () => new Response("{}", { status: 200 }));
  return { fetch };
}

describe("host fetch adapter", () => {
  it("sends path and query to the host, never the placeholder origin", async () => {
    const api = fakeApiClient();
    await hostFetch(api, "/api/forms/")(`${HOST_ORIGIN}/api/forms/checklists?page=2`);
    expect(api.fetch.mock.calls[0]![0]).toBe("/api/forms/checklists?page=2");
  });

  it("sends a JSON body for writes", async () => {
    const api = fakeApiClient();
    await hostFetch(api, "/api/forms/")(`${HOST_ORIGIN}/api/forms/checklists`, {
      method: "POST",
      body: JSON.stringify({ name: "x" }),
    });
    const init = api.fetch.mock.calls[0]![1]!;
    expect(init.method).toBe("POST");
    expect(JSON.parse(String(init.body))).toEqual({ name: "x" });
  });

  it("refuses another origin or another service's path", async () => {
    const api = fakeApiClient();
    const forms = hostFetch(api, "/api/forms/");
    await expect(forms("https://evil.example/api/forms/x")).rejects.toThrow();
    await expect(forms(`${HOST_ORIGIN}/api/platform/users`)).rejects.toThrow();
    const platform = hostFetch(api, "/api/platform/");
    await expect(platform(`${HOST_ORIGIN}/api/forms/checklists`)).rejects.toThrow();
    expect(api.fetch).not.toHaveBeenCalled();
  });
});
