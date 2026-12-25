import { useHost, type ApiClient } from "@getaudits/host-contract";
import { useMemo } from "react";
import { createClient as createFormsClient, type Client as FormsClient } from "./generated/forms/client";
import { createClient as createPlatformClient, type Client as PlatformClient } from "./generated/platform/client";

/**
 * Placeholder origin for the generated clients. Requests never go to it: `hostFetch` strips it
 * and hands the path to the host, which adds the token and, for the forms service, the access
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

export type { FormsClient, PlatformClient };

/** Asks other services where a checklist is used (028 T4). It can call that one route and nothing else. */
export function useUsesClient(): FormsClient {
  const { apiClient } = useHost();
  return useMemo(
    () =>
      createFormsClient({
        baseUrl: HOST_ORIGIN,
        fetch: async (input, init) => {
          const request = input instanceof Request ? input : new Request(input, init);
          const prefix = /^\/api\/(schedules|audits|workflows|notifications|actions)\/checklist-uses\//.exec(new URL(request.url).pathname)?.[0];
          if (!prefix) throw new Error("This client only asks where a checklist is used");
          return hostFetch(apiClient, prefix)(request);
        },
      }),
    [apiClient],
  );
}

/** The forms service client. Pass it as `client` to every generated forms SDK call. */
export function useFormsClient(): FormsClient {
  const { apiClient } = useHost();
  return useMemo(
    () => createFormsClient({ baseUrl: HOST_ORIGIN, fetch: hostFetch(apiClient, "/api/forms/") }),
    [apiClient],
  );
}

/** The platform client, used only for the tag and department lookups (003 plan A6). */
export function usePlatformClient(): PlatformClient {
  const { apiClient } = useHost();
  return useMemo(
    () => createPlatformClient({ baseUrl: HOST_ORIGIN, fetch: hostFetch(apiClient, "/api/platform/") }),
    [apiClient],
  );
}
