/**
 * Types shared by the host and every remote. Entitlement types mirror `EntitlementOut` in
 * services/platform/openapi.json (camelCase on the wire).
 */

export type LicenceType = "FULL" | "LITE" | "GUEST";

export type Session = {
  userId: string;
  name: string;
  tenantId: string;
  licenceType: LicenceType;
};

export type CompanyRef = { id: string; name: string; code: string };

export type PolicyCapsule = {
  policyId: string;
  policyName: string;
  entityIds: string[];
  departmentIds: string[];
  locationIds: string[];
  checklistIds: string[];
  flags: Record<string, unknown>;
};

export type ActionScope = {
  hierarchyPaths: string[];
  tags: string[];
  exactEntityIds: string[];
  departments: string[];
};

/** Feature key (for example `feat:companies`) to the actions it grants. */
export type FeaturePolicy = { actionScopes: Record<string, ActionScope> };

export type Entitlement = {
  policyCapsules: PolicyCapsule[];
  policies: Record<string, FeaturePolicy>;
  flags: Record<string, unknown>;
  actionPlanLimit: number | null;
  userFlags: Record<string, unknown>;
};

/** Fetch that attaches the user's token and `X-Company-Id`. Remotes never see the token. */
export interface ApiClient {
  fetch(path: string, init?: RequestInit): Promise<Response>;
}

export type HostEvents = {
  "company-changed": { companyId: string };
  "signed-out": Record<string, never>;
};

export type HostEventName = keyof HostEvents;

export type Unsubscribe = () => void;

export interface HostApi {
  session: Session;
  company: CompanyRef;
  companies: CompanyRef[];
  entitlement: Entitlement;
  apiClient: ApiClient;
  on<E extends HostEventName>(event: E, handler: (payload: HostEvents[E]) => void): Unsubscribe;
  /**
   * Loads another remote's exposed module, for example `loadModule("actions", "RaiseAction")`
   * for `actions/RaiseAction` (006 T17). Only remotes listed in `remotes.json`, and only names
   * other than `App`, which the host loads itself. Check the module's `default` before use.
   */
  loadModule(remote: string, exposed: string): Promise<ExposedModule>;
}

/** What `HostApi.loadModule` resolves to: the exposed module, its default export unchecked. */
export type ExposedModule = { default: unknown };
