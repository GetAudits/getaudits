import type { ApiClient } from "@getaudits/host-contract";
import { GRANT_HEADER, type GrantSource, moduleServiceOf } from "./grants";

export type ApiClientOptions = {
  /** API origin; empty for same origin. */
  baseUrl: string;
  getToken: () => Promise<string | null>;
  getCompanyId: () => string | null;
  /** Called on a 401, for example to sign out. */
  onUnauthorized?: () => void;
  /** Access grants for module services (ADR-005); platform calls never carry one. */
  grants?: GrantSource;
  fetchImpl?: typeof fetch;
};

/**
 * The fetch remotes use. It adds the token and `X-Company-Id`, and only calls this API's own
 * `/api/` paths, so the token can never be sent to another origin.
 */
export function createApiClient({
  baseUrl,
  getToken,
  getCompanyId,
  onUnauthorized,
  grants,
  fetchImpl = (...args) => fetch(...args),
}: ApiClientOptions): ApiClient {
  return {
    async fetch(path: string, init: RequestInit = {}) {
      if (!path.startsWith("/api/")) {
        throw new Error(`apiClient only calls GetAudits API paths starting with /api/, not "${path}"`);
      }
      const headers = new Headers(init.headers);
      const token = await getToken();
      if (token) headers.set("Authorization", `Bearer ${token}`);
      else headers.delete("Authorization");
      const companyId = getCompanyId();
      if (companyId) headers.set("X-Company-Id", companyId);
      else headers.delete("X-Company-Id");
      if (!headers.has("Accept")) headers.set("Accept", "application/json");
      headers.delete(GRANT_HEADER);
      const service = grants ? moduleServiceOf(path) : null;
      const send = async (force: boolean) => {
        if (service && grants) {
          const grant = await grants.get(service, { force });
          if (grant) headers.set(GRANT_HEADER, grant);
          else headers.delete(GRANT_HEADER);
        }
        return fetchImpl(`${baseUrl}${path}`, { ...init, headers });
      };
      let res = await send(false);
      if (res.status === 401 && service && (await errorCode(res)) === "grant_expired") {
        res = await send(true);
      }
      if (res.status === 401) onUnauthorized?.();
      return res;
    },
  };
}

async function errorCode(res: Response): Promise<string | null> {
  try {
    const body = (await res.clone().json()) as { error?: { code?: string } };
    return body.error?.code ?? null;
  } catch {
    return null;
  }
}

export type ApiErrorBody = { code: string; message: string; requestId?: string };

/** Reads the shared error shape `{ error: { code, message, details, requestId } }`. */
export async function readApiError(res: Response): Promise<ApiErrorBody> {
  try {
    const body = (await res.json()) as { error?: Partial<ApiErrorBody> };
    if (body.error?.code) {
      return { code: body.error.code, message: body.error.message ?? "", requestId: body.error.requestId };
    }
  } catch {
    // Not JSON: fall through to a generic error.
  }
  return { code: `http_${res.status}`, message: res.statusText || `Request failed (${res.status})` };
}
