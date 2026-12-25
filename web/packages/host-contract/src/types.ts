/**
 * Types shared by the host and every remote. Entitlement types mirror `EntitlementOut` in
 * services/platform/openapi.json (camelCase on the wire).
 */

export type LicenceType = "FULL" | "LITE" | "GUEST";

/** The tenant's governance settings every screen needs (009 T14, `MeGovernance` in /me). */
export type Governance = {
  captureAtStart: "off" | "optional" | "required";
  captureAtCompletion: "off" | "optional" | "required";
  stampPhotos: boolean;
  galleryPhotoDetails: boolean;
  /** Metres a position may be off by and still count (standard 100, strict 25). */
  accuracyMeters: number;
  dateFormat: "D MMM YYYY" | "DD/MM/YYYY" | "MM/DD/YYYY" | "YYYY-MM-DD";
  /** 009 T29: how people sign in here, and the password rule the change password screen shows. */
  passwordSignIn?: boolean;
  mobileSignIn?: boolean;
  minPasswordLength?: number;
  /** Minutes without activity before the host signs the person out; 15 when absent. */
  sessionIdleMinutes?: number;
};

export type Session = {
  userId: string;
  name: string;
  tenantId: string;
  licenceType: LicenceType;
  /** 009 T15, T17: absent with an older platform; read it as the defaults then. */
  governance?: Governance;
  /** 009 T18, T19: the account Owner, who alone sees billing. */
  owner?: boolean;
  /** 009 T30 (FR-009-35): the tenant code in the tenant's sign-in address, `/login/<code>`. */
  tenantCode?: string;
  /** 009 T18, T19 (FR-009-33): renewal state for the banner; absent with an older platform. */
  billing?: Billing;
};

export type Billing = {
  /** When the plan ends (UTC ISO); null without an expiry. */
  expiresAt: string | null;
  paymentState: "ok" | "failing" | "halted";
  /** Seven days past expiry: reading only until the Owner pays. */
  readOnly: boolean;
  /** The renewal banner for this person, written by the platform; null when there is none. */
  notice?: string | null;
  /** On a free trial, or after one with no plan chosen yet. */
  trial?: boolean;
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
  /** The person's notifications changed (read, all read); the host refreshes the unread count. */
  "notifications-changed": Record<string, never>;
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
  /**
   * Tells the host the person's notifications changed, for example after marking items read
   * (006 T27), so it refreshes the unread count on the Notifications menu entry at once rather
   * than at its next poll. Emits `notifications-changed`.
   */
  notificationsChanged(): void;
}

/** What `HostApi.loadModule` resolves to: the exposed module, its default export unchecked. */
export type ExposedModule = { default: unknown };
