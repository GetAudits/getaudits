// The signed-in frame is a lazy chunk; loading it here keeps the first test of a file from timing
// the cold import.
import "../src/shell/HostShell";
import { vi } from "vitest";
import type { AuthProvider } from "../src/auth";
import type { MeResponse } from "../src/session/me";

// Made-up values only; never recorded account data.
export const COMPANY_A = { id: "a".repeat(32), name: "North Ltd", code: "C-001" };
export const COMPANY_B = { id: "b".repeat(32), name: "South Ltd", code: "C-002" };

const scope = { hierarchyPaths: [], tags: [], exactEntityIds: [], departments: [] };

export function makeMe(overrides: Partial<MeResponse> = {}): MeResponse {
  return {
    user: {
      id: "1".repeat(32),
      name: "Test Admin",
      email: null,
      phone: null,
      licenseType: "FULL",
      roleIds: [],
      roleNames: ["Admin"],
      tags: [],
      hierarchyNodeId: null,
    },
    tenant: { id: "f".repeat(32), name: "Test Tenant", code: "T1" },
    companies: [COMPANY_A, COMPANY_B],
    entitlement: {
      policyCapsules: [],
      policies: { "feat:companies": { actionScopes: { "company:portal:view": scope } } },
      flags: {},
      actionPlanLimit: null,
      userFlags: {},
    },
    ...overrides,
  };
}

export function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

export const CONFIG_REMOTE = {
  name: "configuration",
  version: "1.0.0",
  entry: "https://app.example.test/remotes/configuration/1.0.0/mf-manifest.json",
  label: "Configuration",
  path: "configuration",
  requires: { anyFeature: ["feat:companies", "feat:locations"], licences: ["FULL" as const] },
};

export const REPORTS_REMOTE = {
  name: "reports",
  version: "2.0.0",
  entry: "https://app.example.test/remotes/reports/2.0.0/mf-manifest.json",
  label: "Reports",
  path: "reports",
  requires: { anyFeature: ["feat:reports"] },
};

export const MANIFEST = { schema: 1 as const, remotes: [CONFIG_REMOTE, REPORTS_REMOTE] };

/** Fetch stub that answers `/remotes.json` and `/api/platform/me`. */
export function makeFetch({ me = makeMe(), manifest = MANIFEST as unknown }: { me?: MeResponse; manifest?: unknown } = {}) {
  return vi.fn(async (url: string | URL | Request) => {
    const path = String(url);
    if (path.endsWith("/remotes.json")) return json(manifest);
    if (path.endsWith("/api/platform/me")) return json(me);
    if (path.endsWith("/api/platform/me/sessions")) return json([]);
    return json({ items: [], total: 0, totalPages: 0, page: 1, size: 20 });
  });
}

/** Remote loader stub: each remote renders a heading with its name. */
export function makeLoader() {
  return {
    register: vi.fn(),
    loadExposed: vi.fn(async (name: string, exposed: string) => ({ default: `${name}/${exposed}` })),
    load: vi.fn(async (name: string) => ({
      default: function StubRemote() {
        return <h1>{`${name} remote`}</h1>;
      },
    })),
  };
}

/** In-memory sign-in for host tests. */
export function makeAuth(signedIn = true) {
  let state = signedIn;
  const auth: AuthProvider & { signedIn: () => boolean } = {
    kind: "fake",
    signedIn: () => state,
    restore: vi.fn(async () => state),
    signIn: vi.fn(async () => {
      state = true;
    }),
    completeSignIn: vi.fn(async () => "/"),
    useTokens: vi.fn(async () => {
      state = true;
    }),
    getAccessToken: vi.fn(async () => (state ? "test-token" : null)),
    signOut: vi.fn(async () => {
      state = false;
    }),
  };
  return auth;
}
