import { useHost, type ApiClient } from "@getaudits/host-contract";
import { useMemo } from "react";
import { createClient, type Client } from "./generated/client";

/**
 * Placeholder origin for the generated client. Requests never go to it: `hostFetch` strips it
 * and hands the path to the host, which adds the token and `X-Company-Id` (FR-001-01).
 */
export const HOST_ORIGIN = "https://host.getaudits.invalid";

/** A fetch that sends the generated client's requests through the host's API client. */
export function hostFetch(apiClient: ApiClient): typeof fetch {
  return async (input: RequestInfo | URL, init?: RequestInit) => {
    const request = input instanceof Request ? input : new Request(input, init);
    const url = new URL(request.url);
    if (url.origin !== HOST_ORIGIN) {
      throw new Error(`The platform client only calls the GetAudits API, not ${url.origin}`);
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

/** A generated-API client bound to a host API client. */
export function createPlatformClient(apiClient: ApiClient): Client {
  return createClient({ baseUrl: HOST_ORIGIN, fetch: hostFetch(apiClient) });
}

/**
 * The platform client for this remote. Pass it as `client` to every generated SDK call; the
 * generated default client is not connected to the host and must not be used.
 */
export function usePlatformClient(): Client {
  const { apiClient } = useHost();
  return useMemo(() => createPlatformClient(apiClient), [apiClient]);
}
