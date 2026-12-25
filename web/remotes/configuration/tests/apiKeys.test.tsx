import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider, type ApiClient } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import REFERENCE from "../../../../docs/public-api/openapi.json";
import { ApiKeysPage } from "../src/api-keys/ApiKeysPage";
import { ApiReferencePage, typeOf } from "../src/api-keys/ApiReferencePage";
import type { ApiKeyOut } from "../src/api/generated/types.gen";
import { REQUIRED_FEATURES } from "../src/features";
import { problem, type Call } from "./fakeAccess";

const T0 = "2026-12-01T09:00:00Z";
const hex = (n: number) => n.toString(16).padStart(32, "0");
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const LIMITS = { perSecond: 10, burst: 20, perDay: 100000, maxActiveKeys: 20, bestEffort: true };
const SECRET = "ga_live_abcd1234_SECRETSECRETSECRETSECRET";

function key(n: number, over: Partial<ApiKeyOut> = {}): ApiKeyOut {
  return {
    id: hex(n),
    name: `Key ${n}`,
    prefix: `ga_live_${n}`,
    permissions: ["reporting:read"],
    companyIds: [],
    locationIds: [],
    status: "active",
    createdAt: T0,
    createdByName: "Ada Lovelace",
    lastUsedAt: null,
    expiresAt: null,
    revokedAt: null,
    previousSecretUntil: null,
    ...over,
  };
}

function fakeKeys(rows: ApiKeyOut[]) {
  const calls: Call[] = [];
  const failures: { method: string; prefix: string; response: () => Response }[] = [];
  let next = 50;
  function handle(method: string, path: string, body: Record<string, unknown>): Response {
    const failure = failures.findIndex((f) => f.method === method && path.startsWith(f.prefix));
    if (failure >= 0) return failures.splice(failure, 1)[0]!.response();
    const base = "/api/platform";
    if (method === "GET" && path === `${base}/api-keys`) return json(200, { items: rows, limits: LIMITS });
    if (method === "GET" && path === `${base}/api-keys/reference`) return json(200, REFERENCE);
    if (method === "GET" && path === `${base}/companies`) {
      const items = [{ id: hex(0xc1), name: "North Ltd", code: "N" }];
      return json(200, { items, total: 1, totalPages: 1, page: 1, size: 100 });
    }
    if (method === "GET" && path === `${base}/locations`) {
      const items = [
        { id: hex(0xa1), name: "Leeds", code: "LDS" },
        { id: hex(0xa2), name: "York", code: "" },
      ];
      return json(200, { items, total: 2, totalPages: 1, page: 1, size: 100 });
    }
    if (method === "POST" && path === `${base}/api-keys`) {
      const made = key(next++, body as Partial<ApiKeyOut>);
      rows.unshift(made);
      return json(201, { key: made, secret: SECRET });
    }
    const m = path.match(/^\/api\/platform\/api-keys\/([0-9a-f]{32})\/(rotate|revoke)$/);
    if (m && method === "POST") {
      const found = rows.find((r) => r.id === m[1])!;
      if (m[2] === "revoke") return json(200, Object.assign(found, { status: "revoked" }));
      Object.assign(found, { previousSecretUntil: "2026-12-02T09:00:00Z" });
      return json(200, { key: found, secret: `${SECRET}2` });
    }
    return problem(404, "not_found", `No fake route for ${method} ${path}`);
  }
  const apiClient: ApiClient = {
    async fetch(path, init = {}) {
      const url = new URL(path, "http://fake.invalid");
      const method = (init.method ?? "GET").toUpperCase();
      const body = typeof init.body === "string" ? JSON.parse(init.body) : {};
      calls.push({ method, path: url.pathname, query: url.searchParams, body });
      return handle(method, url.pathname, body);
    },
  };
  return {
    apiClient,
    calls,
    failNext: (method: string, prefix: string, response: () => Response) => failures.push({ method, prefix, response }),
  };
}

function setup(
  rows: ApiKeyOut[] = [key(1), key(2, { status: "revoked", name: "Old" })],
  features = REQUIRED_FEATURES,
  Page = ApiKeysPage,
) {
  const platform = fakeKeys(rows);
  const host = createFakeHost({ features, apiClient: platform.apiClient }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter initialEntries={["/configuration/api-keys"]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Page />
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { platform, user, ...view };
}

const lastBody = (platform: ReturnType<typeof fakeKeys>, method: string, path: string) =>
  platform.calls.filter((c) => c.method === method && c.path === path).at(-1)?.body;

describe("API keys", () => {
  it("lists keys with their limits and passes the accessibility check (AC-011-09)", async () => {
    const { container } = setup();
    const table = await screen.findByRole("table", { name: "API keys" });
    const row = (await within(table).findByText("Key 1")).closest("tr")!;
    expect(row.textContent).toContain("Read reporting");
    expect(row.textContent).toContain("Never");
    expect(row.textContent).toContain("Whole organisation");
    expect(within(table).getByText("Old").closest("tr")!.textContent).toContain("Revoked");
    expect(screen.getByRole("button", { name: "Actions for Key 1" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Revoke Old" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Actions for Old" })).toBeNull();
    expect(screen.getByText(/10 requests a second, with bursts of 20, and 100,000 requests a day/)).toBeTruthy();
    expect(screen.getByText(/best-effort basis/)).toBeTruthy();
    expect(await axe(container)).toHaveNoViolations();
  });

  it("creates a key with permissions, limits and expiry, and shows the secret once", async () => {
    const { platform, user, container } = setup();
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    await user.click(await screen.findByRole("button", { name: "Add API key" }));
    const dialog = await screen.findByRole("dialog", { name: "Add API key" });
    await user.click(within(dialog).getByRole("button", { name: "Create key" }));
    expect(await within(dialog).findByText("Enter a name")).toBeTruthy();
    expect(within(dialog).getByText("Choose at least one permission")).toBeTruthy();

    await user.type(within(dialog).getByLabelText(/Name/), "Payroll sync");
    await user.click(within(dialog).getByRole("checkbox", { name: "Write users" }));
    await user.click(within(dialog).getByRole("checkbox", { name: "Read reporting" }));
    const locations = await within(dialog).findByRole("combobox", { name: /Limit to locations/ });
    await user.type(locations, "Leeds (LDS){Enter}");
    expect(await axe(container)).toHaveNoViolations();
    await user.click(within(dialog).getByRole("button", { name: "Create key" }));
    await waitFor(() =>
      expect(lastBody(platform, "POST", "/api/platform/api-keys")).toEqual({
        name: "Payroll sync",
        permissions: ["reporting:read", "users:write"],
        companyIds: [],
        locationIds: [hex(0xa1)],
        expiresAt: null,
      }),
    );
    const secret = await screen.findByRole("dialog", { name: "Key Payroll sync created" });
    expect(within(secret).getByText(/will not be shown again/)).toBeTruthy();
    expect((within(secret).getByLabelText("API key") as HTMLInputElement).value).toBe(SECRET);
    await user.click(within(secret).getByRole("button", { name: "Copy key" }));
    expect(writeText).toHaveBeenCalledWith(SECRET);
    expect(await within(secret).findByText("Key copied.")).toBeTruthy();
    await user.click(within(secret).getByRole("button", { name: "I have saved the key" }));
    await waitFor(() => expect(screen.queryByDisplayValue(SECRET)).toBeNull());
    expect(document.body.textContent).not.toContain(SECRET);
  });

  it("keeps Create off when the limits cannot be loaded, until they load again", async () => {
    // CodeAnt on #403: an empty limit means every company, so a failed load must not allow one.
    const { platform, user } = setup();
    platform.failNext("GET", "/api/platform/companies", () => problem(503, "unavailable", "Try later"));
    await user.click(await screen.findByRole("button", { name: "Add API key" }));
    const dialog = await screen.findByRole("dialog", { name: "Add API key" });
    expect(await within(dialog).findByText(/Companies and locations could not be loaded/)).toBeTruthy();
    expect(within(dialog).getByRole("button", { name: "Create key" })).toHaveProperty("disabled", true);
    expect(within(dialog).queryByRole("combobox", { name: /Limit to companies/ })).toBeNull();
    await user.click(within(dialog).getByRole("button", { name: "Try again" }));
    expect(await within(dialog).findByRole("combobox", { name: /Limit to companies/ })).toBeTruthy();
    expect(within(dialog).getByRole("button", { name: "Create key" })).toHaveProperty("disabled", false);
  });

  it("shows a taken name on the field", async () => {
    const { platform, user } = setup();
    platform.failNext("POST", "/api/platform/api-keys", () => problem(409, "name_taken", "Another active key has this name"));
    await user.click(await screen.findByRole("button", { name: "Add API key" }));
    const dialog = await screen.findByRole("dialog", { name: "Add API key" });
    await user.type(within(dialog).getByLabelText(/Name/), "Key 1");
    await user.click(within(dialog).getByRole("checkbox", { name: "Read actions" }));
    await waitFor(() => expect(within(dialog).getByRole("button", { name: "Create key" })).toHaveProperty("disabled", false));
    await user.click(within(dialog).getByRole("button", { name: "Create key" }));
    expect(await within(dialog).findByText("Another active key has this name")).toBeTruthy();
  });

  it("rotates after confirming and shows the new secret with the 24 hour note", async () => {
    const { platform, user } = setup();
    await user.click(await screen.findByRole("button", { name: "Actions for Key 1" }));
    await user.click(await screen.findByRole("button", { name: "Rotate Key 1" }));
    const confirm = await screen.findByRole("dialog", { name: "Rotate key?" });
    expect(confirm.textContent).toContain("24 hours");
    await user.click(within(confirm).getByRole("button", { name: "Rotate" }));
    const secret = await screen.findByRole("dialog", { name: "New secret for Key 1" });
    expect((within(secret).getByLabelText("API key") as HTMLInputElement).value).toBe(`${SECRET}2`);
    expect(platform.calls.some((c) => c.path === `/api/platform/api-keys/${hex(1)}/rotate`)).toBe(true);
  });

  it("revokes after confirming", async () => {
    const { platform, user } = setup();
    await user.click(await screen.findByRole("button", { name: "Actions for Key 1" }));
    await user.click(await screen.findByRole("button", { name: "Revoke Key 1" }));
    const confirm = await screen.findByRole("dialog", { name: "Revoke key?" });
    expect(confirm.textContent).toContain("stops working at once");
    await user.click(within(confirm).getByRole("button", { name: "Revoke" }));
    expect(await screen.findByText("Key 1 revoked")).toBeTruthy();
    expect(platform.calls.some((c) => c.path === `/api/platform/api-keys/${hex(1)}/revoke`)).toBe(true);
  });

  it("offers no create, rotate or revoke to a viewer, and no new key at the limit", async () => {
    setup([key(1)], { "feat:api_keys": ["api_key:portal:view"] });
    await screen.findByRole("table", { name: "API keys" });
    expect(screen.queryByRole("button", { name: "Add API key" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Rotate Key 1" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Revoke Key 1" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Actions for Key 1" })).toBeNull();
  });

  it("disables Add API key when 20 keys are active", async () => {
    setup(Array.from({ length: 20 }, (_, i) => key(i + 1)));
    await screen.findByRole("table", { name: "API keys" });
    expect(screen.getByRole("button", { name: "Add API key" })).toHaveProperty("disabled", true);
    expect(screen.getByText(/revoke one to make another/)).toBeTruthy();
  });

  it("downloads the OpenAPI document from the keys page (FR-011-11)", async () => {
    const { user } = setup();
    const createObjectURL = vi.fn().mockReturnValue("blob:reference");
    const revokeObjectURL = vi.fn();
    Object.assign(URL, { createObjectURL, revokeObjectURL });
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
    expect(screen.getByRole("link", { name: "API reference" }).getAttribute("href")).toBe(
      "/configuration/api-reference",
    );
    await user.click(screen.getByRole("button", { name: "More actions" }));
    await user.click(await screen.findByRole("button", { name: "Download OpenAPI document" }));
    await waitFor(() => expect(click).toHaveBeenCalledTimes(1));
    const blob = createObjectURL.mock.calls[0]![0] as Blob;
    expect(JSON.parse(await blob.text())).toEqual(REFERENCE);
    expect((click.mock.contexts[0] as HTMLAnchorElement).download).toBe("getaudits-public-api-v1.0.0.json");
    expect(revokeObjectURL).toHaveBeenCalledWith("blob:reference");
    click.mockRestore();
  });
});

describe("API reference", () => {
  it("shows every operation of the published document and passes the accessibility check", async () => {
    const { container } = setup(undefined, undefined, ApiReferencePage);
    expect(await screen.findByRole("heading", { name: "GET /v1/locations" })).toBeTruthy();
    const count = Object.values(REFERENCE.paths).reduce((n, ops) => n + Object.keys(ops).length, 0);
    expect(container.querySelectorAll(".ga-reference__operation")).toHaveLength(count);
    expect(screen.getByRole("heading", { name: "POST /v1/actions" })).toBeTruthy();
    expect(screen.getByRole("table", { name: "Error" })).toBeTruthy();
    expect(screen.getByText(/best-effort basis/)).toBeTruthy();
    expect(screen.getByText(/429: Over the key's limits/)).toBeTruthy();
    expect(await axe(container)).toHaveNoViolations();
  });

  it("describes types in plain words", () => {
    expect(typeOf({ type: "array", items: { $ref: "#/components/schemas/PublicLocation" } })).toBe(
      "list of PublicLocation",
    );
    expect(typeOf({ anyOf: [{ type: "string", format: "date-time" }, { type: "null" }] })).toBe("date-time or null");
    expect(typeOf({ enum: ["open", "closed"] })).toBe('one of "open", "closed"');
    expect(typeOf(undefined)).toBe("any");
  });
});
