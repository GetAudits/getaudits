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
    getAccessToken: vi.fn(async () => (state ? "test-token" : null)),
    signOut: vi.fn(async () => {
      state = false;
    }),
  };
  return auth;
}
