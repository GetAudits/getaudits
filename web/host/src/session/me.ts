import type { CompanyRef, Entitlement, LicenceType, Session } from "@getaudits/host-contract";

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
  };
  tenant: { id: string; name: string; code: string };
  companies: CompanyRef[];
  entitlement: Entitlement;
};

const LICENCES: LicenceType[] = ["FULL", "LITE", "GUEST"];

/** Host contract session from `/me`. The API spells it `licenseType`; the contract `licenceType`. */
export function toSession(me: MeResponse): Session {
  const licence = me.user.licenseType.toUpperCase() as LicenceType;
  if (!LICENCES.includes(licence)) throw new Error(`Unknown licence type "${me.user.licenseType}"`);
  return { userId: me.user.id, name: me.user.name, tenantId: me.tenant.id, licenceType: licence };
}
