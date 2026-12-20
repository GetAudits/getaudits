import { unwrap } from "../api/errors";
import type { Client } from "../api/generated/client";
import {
  createApiKeyApiPlatformApiKeysPost,
  listApiKeysApiPlatformApiKeysGet,
  listCompaniesApiPlatformCompaniesGet,
  listLocationsApiPlatformLocationsGet,
  revokeApiKeyApiPlatformApiKeysKeyIdRevokePost,
  rotateApiKeyApiPlatformApiKeysKeyIdRotatePost,
} from "../api/generated/sdk.gen";
import type { ApiKeyIn, ApiKeyList, ApiKeyOut, ApiKeySecretOut } from "../api/generated/types.gen";

export type { ApiKeyIn, ApiKeyList, ApiKeyOut, ApiKeySecretOut };
export type Permission = ApiKeyIn["permissions"][number];

/** FR-011-02, in the order the page shows them. */
export const PERMISSIONS: { value: Permission; label: string; hint: string }[] = [
  { value: "reporting:read", label: "Read reporting", hint: "Audits, answers, actions and schedule completion" },
  { value: "locations:write", label: "Write locations", hint: "Create and update locations by external id" },
  { value: "users:write", label: "Write users", hint: "Create, update and invite people by external id" },
  { value: "departments:write", label: "Write departments", hint: "Create and update departments by external id" },
  { value: "actions:read", label: "Read actions", hint: "Actions with their history and comments" },
  { value: "actions:write", label: "Write actions", hint: "Raise actions and add comments" },
  { value: "schedules:read", label: "Read schedules", hint: "Schedules and occurrences" },
  { value: "schedules:write", label: "Write schedules", hint: "Create, change and archive schedules" },
];
export const PERMISSION_LABEL: Record<string, string> = Object.fromEntries(PERMISSIONS.map((p) => [p.value, p.label]));

export const STATUS_LABEL: Record<ApiKeyOut["status"], string> = {
  active: "Active",
  expired: "Expired",
  revoked: "Revoked",
};

export const listApiKeys = (client: Client, signal?: AbortSignal): Promise<ApiKeyList> =>
  unwrap(listApiKeysApiPlatformApiKeysGet({ client, signal }));

export const createApiKey = (client: Client, body: ApiKeyIn): Promise<ApiKeySecretOut> =>
  unwrap(createApiKeyApiPlatformApiKeysPost({ client, body }));

export const rotateApiKey = (client: Client, id: string): Promise<ApiKeySecretOut> =>
  unwrap(rotateApiKeyApiPlatformApiKeysKeyIdRotatePost({ client, path: { key_id: id } }));

export const revokeApiKey = (client: Client, id: string): Promise<ApiKeyOut> =>
  unwrap(revokeApiKeyApiPlatformApiKeysKeyIdRevokePost({ client, path: { key_id: id } }));

export type ScopeChoice = { id: string; label: string };

const PAGE = 100;
const MAX_PAGES = 50;

/** Every active company and location, for the key's optional limits (FR-011-02). */
export async function scopeChoices(
  client: Client,
  signal?: AbortSignal,
): Promise<{ companies: ScopeChoice[]; locations: ScopeChoice[] }> {
  const companies: ScopeChoice[] = [];
  for (let page = 1; page <= MAX_PAGES; page++) {
    const out = await unwrap(
      listCompaniesApiPlatformCompaniesGet({ client, signal, query: { page, size: PAGE, status: 1 } }),
    );
    companies.push(...out.items.map((c) => ({ id: c.id, label: c.code ? `${c.name} (${c.code})` : c.name })));
    if (page >= out.totalPages) break;
  }
  const locations: ScopeChoice[] = [];
  for (let page = 1; page <= MAX_PAGES; page++) {
    const out = await unwrap(
      listLocationsApiPlatformLocationsGet({ client, signal, query: { page, size: PAGE, status: 1 } }),
    );
    locations.push(...out.items.map((l) => ({ id: l.id, label: l.code ? `${l.name} (${l.code})` : l.name })));
    if (page >= out.totalPages) break;
  }
  return { companies, locations };
}
