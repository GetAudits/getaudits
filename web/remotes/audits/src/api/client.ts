import { useHost, type ApiClient } from "@getaudits/host-contract";
import { useMemo } from "react";
import { createClient as createAuditsClient, type Client as AuditsClient } from "./generated/audits/client";
import { createClient as createPlatformClient, type Client as PlatformClient } from "./generated/platform/client";

/**
 * Placeholder origin for the generated clients. Requests never go to it: `hostFetch` strips it
 * and hands the path to the host, which adds the token and, for the audits service, the access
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

export type { AuditsClient, PlatformClient };

function useClient<C>(create: (config: { baseUrl: string; fetch: typeof fetch }) => C, prefix: string): C {
  const { apiClient } = useHost();
  return useMemo(() => create({ baseUrl: HOST_ORIGIN, fetch: hostFetch(apiClient, prefix) }), [apiClient, create, prefix]);
}

/** The audits service client. Pass it as `client` to every generated audits SDK call. */
export function useAuditsClient(): AuditsClient {
  return useClient(createAuditsClient, "/api/audits/");
}

/** The platform client: start screen picks and department names (005 plan A8). */
export function usePlatformClient(): PlatformClient {
  return useClient(createPlatformClient, "/api/platform/");
}
