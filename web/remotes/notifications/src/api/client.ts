import { useHost, type ApiClient } from "@getaudits/host-contract";
import { useMemo } from "react";
import { createClient as createNotificationsClient, type Client as NotificationsClient } from "./generated/notifications/client";
import { createClient as createFormsClient, type Client as FormsClient } from "./generated/forms/client";
import { createClient as createPlatformClient, type Client as PlatformClient } from "./generated/platform/client";

/**
 * Placeholder origin for the generated clients. Requests never go to it: `hostFetch` strips it
 * and hands the path to the host, which adds the token and, for module services, the access
 * grant (ADR-005). The remote never reads a token.
 */
export const HOST_ORIGIN = "https://host.getaudits.invalid";

/** A fetch that sends one generated client's requests, under `prefix` only, through the host. */
export function hostFetch(apiClient: ApiClient, prefix: string): typeof fetch {
  return async (input: RequestInfo | URL, init?: RequestInit) => {
    const request = input instanceof Request ? input : new Request(input, init);
    const url = new URL(request.url);
    if (url.origin !== HOST_ORIGIN || !url.pathname.startsWith(prefix)) {
      throw new Error(`This client only calls ${prefix} through the host, not ${url.href}`);
    }
    const method = request.method.toUpperCase();
    const body = method === "GET" || method === "HEAD" ? undefined : await request.text();
    return apiClient.fetch(`${url.pathname}${url.search}`, {
      method,
      headers: request.headers,
      body: body === "" ? undefined : body,
      signal: request.signal,
    });
  };
}

export type { NotificationsClient, FormsClient, PlatformClient };

function useClient<C>(create: (config: { baseUrl: string; fetch: typeof fetch }) => C, prefix: string): C {
  const { apiClient } = useHost();
  return useMemo(() => create({ baseUrl: HOST_ORIGIN, fetch: hostFetch(apiClient, prefix) }), [apiClient, create, prefix]);
}

/** The notifications service client. Pass it as `client` to every generated notifications SDK call. */
export function useNotificationsClient(): NotificationsClient {
  return useClient(createNotificationsClient, "/api/notifications/");
}

/** The forms client: published checklists and their questions. */
export function useFormsClient(): FormsClient {
  return useClient(createFormsClient, "/api/forms/");
}

/** The platform client: people, roles, locations, levels and departments to pick. */
export function usePlatformClient(): PlatformClient {
  return useClient(createPlatformClient, "/api/platform/");
}
