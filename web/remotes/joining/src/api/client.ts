import { useHost, type ApiClient } from "@getaudits/host-contract";
import { useMemo } from "react";
import { createClient, type Client as JoiningClient } from "./generated/joining/client";
import { createClient as createPlatformClient, type Client as PlatformClient } from "./generated/platform/client";

/**
 * Placeholder origin for the generated clients. Requests never go to it: `hostFetch` strips it and
 * hands the path to the host, which adds the token and the access grant (ADR-005). The remote
 * never reads a token.
 */
export const HOST_ORIGIN = "https://host.getaudits.invalid";
export const JOINING_PREFIX = "/api/joining/";
export const PLATFORM_PREFIX = "/api/platform/";

/** A fetch that sends a generated client's requests, under `prefix` only, through the host. */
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

/** The joining service: invitations, their settings and the staff routes. */
export function useJoiningClient(): JoiningClient {
  const { apiClient } = useHost();
  return useMemo(() => createClient({ baseUrl: HOST_ORIGIN, fetch: hostFetch(apiClient, JOINING_PREFIX) }), [apiClient]);
}

/** The platform service, for the roles, locations and free licences an invitation offers. */
export function usePlatformClient(): PlatformClient {
  const { apiClient } = useHost();
  return useMemo(() => createPlatformClient({ baseUrl: HOST_ORIGIN, fetch: hostFetch(apiClient, PLATFORM_PREFIX) }), [apiClient]);
}
