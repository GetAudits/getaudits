import { unwrap } from "../api/errors";
import type { Client } from "../api/generated/client";
import {
  accessPreviewApiPlatformAccessPreviewPost,
  archivePolicyApiPlatformPoliciesPolicyIdArchivePost,
  archiveRoleApiPlatformRolesRoleIdArchivePost,
  createPolicyApiPlatformPoliciesPost,
  createRoleApiPlatformRolesPost,
  getCatalogueApiPlatformPermissionCatalogueGet,
  getLocationApiPlatformLocationsLocationIdGet,
  listCompaniesApiPlatformCompaniesGet,
  listPoliciesApiPlatformPoliciesGet,
  listRolesApiPlatformRolesGet,
  restorePolicyApiPlatformPoliciesPolicyIdRestorePost,
  restoreRoleApiPlatformRolesRoleIdRestorePost,
  updatePolicyApiPlatformPoliciesPolicyIdPut,
  updateRoleApiPlatformRolesRoleIdPut,
} from "../api/generated/sdk.gen";
import type {
  CatalogueOut,
  CatalogueRowOut,
  CompanyOut,
  LocationOut,
  PagePolicyOut,
  PageRoleOut,
  PolicyIn,
  PolicyOut,
  PreviewIn,
  PreviewOut,
  RoleIn,
  RoleOut,
} from "../api/generated/types.gen";

export type { CatalogueOut, CatalogueRowOut, CompanyOut, PolicyIn, PolicyOut, PreviewOut, RoleIn, RoleOut };

export type Level = "off" | "read" | "edit" | "full";
export const LEVELS: Level[] = ["off", "read", "edit", "full"];
export const LEVEL_LABEL: Record<string, string> = {
  off: "Off",
  read: "Read only",
  edit: "Edit",
  full: "Full",
  outside: "Outside your access",
};
export const rank = (level: string) => LEVELS.indexOf(level as Level);

export type AccessQuery = { page: number; size: number; archived: boolean };
export const DEFAULT_ACCESS_QUERY: AccessQuery = { page: 1, size: 25, archived: false };

/** Role list filters; "" means any. */
export type RoleQuery = AccessQuery & { search: string; licence: "" | "FULL" | "LITE" | "GUEST" };
export const DEFAULT_ROLE_QUERY: RoleQuery = { ...DEFAULT_ACCESS_QUERY, search: "", licence: "" };

export function listRoles(client: Client, q: RoleQuery, signal?: AbortSignal): Promise<PageRoleOut> {
  return unwrap(
    listRolesApiPlatformRolesGet({
      client,
      signal,
      query: {
        page: q.page,
        size: q.size,
        status: q.archived ? 2 : 1,
        search: q.search || undefined,
        licence: q.licence || undefined,
      },
    }),
  );
}

/** Permission set list filters (FR-002-21); "" means any. */
export type PolicyQuery = AccessQuery & {
  search: string;
  licence: "" | "FULL" | "LITE" | "GUEST";
  feature: string;
  scope: "" | "all" | "limited";
  dataScope: "" | "companies" | "locations" | "tags" | "hierarchy" | "departments";
  roles: "" | "used" | "unused";
  users: "" | "with" | "without";
};
export const DEFAULT_POLICY_QUERY: PolicyQuery = {
  ...DEFAULT_ACCESS_QUERY,
  search: "",
  licence: "",
  feature: "",
  scope: "",
  dataScope: "",
  roles: "",
  users: "",
};

export function listPolicies(client: Client, q: PolicyQuery, signal?: AbortSignal): Promise<PagePolicyOut> {
  return unwrap(
    listPoliciesApiPlatformPoliciesGet({
      client,
      signal,
      query: {
        page: q.page,
        size: q.size,
        status: q.archived ? 2 : 1,
        search: q.search || undefined,
        licence: q.licence || undefined,
        feature: q.feature || undefined,
        scope: q.scope || undefined,
        dataScope: q.dataScope || undefined,
        roles: q.roles || undefined,
        users: q.users || undefined,
      },
    }),
  );
}

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** "2 full, 1 read only" from a set's levels, highest first (FR-002-21). */
export function accessSummary(levels: Record<string, string>): string {
  const counts = [...LEVELS].reverse().flatMap((level) => {
    const n = Object.values(levels).filter((l) => l === level).length;
    return level !== "off" && n ? [`${n} ${LEVEL_LABEL[level]!.toLowerCase()}`] : [];
  });
  return counts.length ? counts.join(", ") : "No access";
}

/** Which data a set covers, or "All data" when it selects nothing (FR-002-21, 25). */
export function scopeSummary(p: PolicyOut): string {
  const parts = [
    p.companyIds.length ? plural(p.companyIds.length, "company", "companies") : "",
    p.locationIds.length ? plural(p.locationIds.length, "location", "locations") : "",
    p.locationTags.length ? `Tags: ${p.locationTags.join(", ")}` : "",
    p.hierarchyNodeIds.length ? plural(p.hierarchyNodeIds.length, "hierarchy node", "hierarchy nodes") : "",
    p.departmentIds.length ? plural(p.departmentIds.length, "department", "departments") : "",
  ].filter(Boolean);
  return parts.length ? parts.join("; ") : "All data";
}

/** One location by id, for the names of locations a set already holds. */
export function getLocation(client: Client, id: string, signal?: AbortSignal): Promise<LocationOut> {
  return unwrap(getLocationApiPlatformLocationsLocationIdGet({ client, signal, path: { location_id: id } }));
}

/** Every active permission set, for the role form (a role holds at most 50). */
export async function activePolicies(client: Client, signal?: AbortSignal): Promise<PolicyOut[]> {
  return (await unwrap(listPoliciesApiPlatformPoliciesGet({ client, signal, query: { size: 100, status: 1 } })))
    .items;
}

export async function activeCompanies(client: Client, signal?: AbortSignal): Promise<CompanyOut[]> {
  return (await unwrap(listCompaniesApiPlatformCompaniesGet({ client, signal, query: { size: 100 } }))).items;
}

export function catalogue(client: Client, signal?: AbortSignal): Promise<CatalogueOut> {
  return unwrap(getCatalogueApiPlatformPermissionCatalogueGet({ client, signal }));
}

export function createRole(client: Client, body: RoleIn): Promise<RoleOut> {
  return unwrap(createRoleApiPlatformRolesPost({ client, body }));
}

/** `confirm` applies a licence change that removes the role from its users (FR-002-19). */
export function updateRole(client: Client, id: string, body: RoleIn, confirm = false): Promise<RoleOut> {
  return unwrap(
    updateRoleApiPlatformRolesRoleIdPut({
      client,
      path: { role_id: id },
      body,
      query: confirm ? { confirm: true } : undefined,
    }),
  );
}

export function archiveRole(client: Client, id: string): Promise<RoleOut> {
  return unwrap(archiveRoleApiPlatformRolesRoleIdArchivePost({ client, path: { role_id: id } }));
}

export function restoreRole(client: Client, id: string): Promise<RoleOut> {
  return unwrap(restoreRoleApiPlatformRolesRoleIdRestorePost({ client, path: { role_id: id } }));
}

export function createPolicy(client: Client, body: PolicyIn): Promise<PolicyOut> {
  return unwrap(createPolicyApiPlatformPoliciesPost({ client, body }));
}

export function updatePolicy(client: Client, id: string, body: PolicyIn): Promise<PolicyOut> {
  return unwrap(updatePolicyApiPlatformPoliciesPolicyIdPut({ client, path: { policy_id: id }, body }));
}

export function archivePolicy(client: Client, id: string): Promise<PolicyOut> {
  return unwrap(archivePolicyApiPlatformPoliciesPolicyIdArchivePost({ client, path: { policy_id: id } }));
}

export function restorePolicy(client: Client, id: string): Promise<PolicyOut> {
  return unwrap(restorePolicyApiPlatformPoliciesPolicyIdRestorePost({ client, path: { policy_id: id } }));
}

export function preview(client: Client, body: PreviewIn, signal?: AbortSignal): Promise<PreviewOut> {
  return unwrap(accessPreviewApiPlatformAccessPreviewPost({ client, signal, body }));
}
