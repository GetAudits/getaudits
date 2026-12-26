import type { Billing, CompanyRef, Entitlement, Governance, LicenceType, Session } from "@getaudits/host-contract";

/** `GET /api/platform/me` response (`MeResponse` in services/platform/openapi.json). */
export type MeResponse = {
  user: {
    id: string;
    name: string;
    email: string | null;
    phone: string | null;
    licenseType: string;
    roleIds: string[];
    roleNames: string[];
    tags: string[];
    hierarchyNodeId: string | null;
    /** 009 T18. */
    isOwner?: boolean;
    /** 009 T29: a verified mobile signs in by code; an expired password is changed first. */
    mobileVerified?: boolean;
    mustChangePassword?: boolean;
    /** 031: an authenticator code at sign-in; until a required one is on, nothing else opens. */
    secondStepOn?: boolean;
    secondStepRequired?: boolean;
  };
  tenant: { id: string; name: string; code: string };
  companies: CompanyRef[];
  entitlement: Entitlement;
  /** 008 A7: `required` while the tenant's get started is not done and the user has full checklist access. */
  getStarted?: { required: boolean; industry: string | null };
  /** 009 T14: location capture, photo stamps and the date format. */
  governance?: Governance;
  /** 009 T18: renewal state for the banner. */
  billing?: Billing;
  /** 027: messages from GetAudits showing now, for this person. */
  announcements?: Announcement[];
};

export type Announcement = { id: string; kind: "new" | "planned" | "problem"; title: string; body: string };

const LICENCES: LicenceType[] = ["FULL", "LITE", "GUEST"];

/** Host contract session from `/me`. The API spells it `licenseType`; the contract `licenceType`. */
export function toSession(me: MeResponse): Session {
  const licence = me.user.licenseType.toUpperCase() as LicenceType;
  if (!LICENCES.includes(licence)) throw new Error(`Unknown licence type "${me.user.licenseType}"`);
  return {
    userId: me.user.id,
    name: me.user.name,
    tenantId: me.tenant.id,
    licenceType: licence,
    governance: me.governance,
    owner: me.user.isOwner === true,
    tenantCode: me.tenant.code,
    billing: me.billing,
  };
}
