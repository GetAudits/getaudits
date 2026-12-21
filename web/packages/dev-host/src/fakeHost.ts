import {
  createEventBus,
  type ActionScope,
  type ApiClient,
  type CompanyRef,
  type Entitlement,
  type ExposedModule,
  type Governance,
  type HostApi,
  type LicenceType,
  type Session,
} from "@getaudits/host-contract";

// Made-up values only (never recorded account data). Ids are 32 lowercase hex characters.
export const DEV_COMPANIES: CompanyRef[] = [
  { id: "00000000000000000000000000000c01", name: "Dev Company North", code: "DEV-N" },
  { id: "00000000000000000000000000000c02", name: "Dev Company South", code: "DEV-S" },
];

export const DEV_SESSION: Session = {
  userId: "00000000000000000000000000000d01",
  name: "Dev User",
  tenantId: "00000000000000000000000000000e01",
  licenceType: "FULL",
};

const FULL_SCOPE: ActionScope = { hierarchyPaths: [], tags: [], exactEntityIds: [], departments: [] };

export type FakeHostOptions = {
  /** Feature key to the actions it grants, for example `{ "feat:companies": ["company:portal:view"] }`. */
  features?: Record<string, string[]>;
  licenceType?: LicenceType;
  /** The tenant's governance settings in the session (009 T15, T17); none by default. */
  governance?: Governance;
  companies?: CompanyRef[];
  /** API origin for real calls, for example `http://localhost:8000`. */
  apiBase?: string;
  /** Bearer token for real calls (local fake issuer only). */
  token?: string;
  /** Replaces the API client, for tests. */
  apiClient?: ApiClient;
  /** What `loadModule` returns, keyed `<remote>/<exposed>`; anything else is refused. */
  modules?: Record<string, ExposedModule>;
  /** The tenant's flags in `/me`, for example `{ ai: true }` while AI is on (010 T9). */
  flags?: Record<string, unknown>;
};

export function entitlementFor(features: Record<string, string[]>): Entitlement {
  return {
    policyCapsules: [],
    policies: Object.fromEntries(
      Object.entries(features).map(([feature, actions]) => [
        feature,
        { actionScopes: Object.fromEntries(actions.map((a) => [a, FULL_SCOPE])) },
      ]),
    ),
    flags: {},
    actionPlanLimit: null,
    userFlags: {},
  };
}

export type FakeHost = {
  /** The current HostApi; a new object after each company change. */
  host: () => HostApi;
  selectCompany: (companyId: string) => void;
  signOut: () => void;
};

/**
 * A HostApi like the real host's, for the stub host and remote tests. The API client adds the
 * token and `X-Company-Id` like the host's does.
 */
export function createFakeHost(options: FakeHostOptions = {}): FakeHost {
  const bus = createEventBus();
  const companies = options.companies ?? DEV_COMPANIES;
  if (companies.length === 0) throw new Error("The fake host needs at least one company");
  let company = companies[0]!;
  const session = {
    ...DEV_SESSION,
    licenceType: options.licenceType ?? DEV_SESSION.licenceType,
    ...(options.governance ? { governance: options.governance } : {}),
  };
  const entitlement = { ...entitlementFor(options.features ?? {}), flags: options.flags ?? {} };
  const apiBase = (options.apiBase ?? "").replace(/\/$/, "");
  const apiClient: ApiClient = options.apiClient ?? {
    fetch(path, init = {}) {
      if (!path.startsWith("/api/")) throw new Error(`apiClient only calls /api/ paths, not "${path}"`);
      const headers = new Headers(init.headers);
      if (options.token) headers.set("Authorization", `Bearer ${options.token}`);
      headers.set("X-Company-Id", company.id);
      if (!headers.has("Accept")) headers.set("Accept", "application/json");
      return fetch(`${apiBase}${path}`, { ...init, headers });
    },
  };

  const modules = options.modules ?? {};
  async function loadModule(remote: string, exposed: string): Promise<ExposedModule> {
    const mod = modules[`${remote}/${exposed}`];
    if (!mod) throw new Error(`Module ${remote}/${exposed} is not available`);
    return mod;
  }

  let current: HostApi = build();
  function build(): HostApi {
    const notificationsChanged = () => bus.emit("notifications-changed", {});
    return { session, company, companies, entitlement, apiClient, on: bus.on, loadModule, notificationsChanged };
  }

  return {
    host: () => current,
    selectCompany(companyId) {
      const next = companies.find((c) => c.id === companyId);
      if (!next || next.id === company.id) return;
      company = next;
      current = build();
      bus.emit("company-changed", { companyId: next.id });
    },
    signOut() {
      bus.emit("signed-out", {});
    },
  };
}
