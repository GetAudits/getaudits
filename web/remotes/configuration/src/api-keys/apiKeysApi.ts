import { unwrap } from "../api/errors";
import type { Client } from "../api/generated/client";
import {
  apiReferenceApiPlatformApiKeysReferenceGet,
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

/** The public API reference (OpenAPI 3.1), as much of it as the reference page reads (FR-011-11). */
export type SchemaNode = {
  $ref?: string;
  type?: string | string[];
  format?: string;
  enum?: unknown[];
  items?: SchemaNode;
  anyOf?: SchemaNode[];
  properties?: Record<string, SchemaNode>;
  required?: string[];
  description?: string;
  title?: string;
  maxLength?: number;
  maximum?: number;
  minimum?: number;
};
export type Parameter = { name: string; in: string; required?: boolean; description?: string; schema?: SchemaNode };
export type Operation = {
  operationId: string;
  summary?: string;
  description?: string;
  tags?: string[];
  parameters?: Parameter[];
  requestBody?: { content?: Record<string, { schema?: SchemaNode }> };
  responses: Record<string, { description?: string; $ref?: string }>;
};
export type Reference = {
  openapi: string;
  info: { title: string; version: string; description?: string };
  paths: Record<string, Record<string, Operation>>;
  components: {
    schemas: Record<string, SchemaNode>;
    responses?: Record<string, { description?: string }>;
  };
};

export const getReference = (client: Client, signal?: AbortSignal): Promise<Reference> =>
  unwrap(apiReferenceApiPlatformApiKeysReferenceGet({ client, signal })) as Promise<Reference>;

/** Saves the reference as a file, for developers who build the integration (FR-011-11). */
export function downloadReference(reference: Reference): void {
  const blob = new Blob([JSON.stringify(reference, null, 2) + "\n"], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `getaudits-public-api-v${reference.info.version}.json`;
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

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
