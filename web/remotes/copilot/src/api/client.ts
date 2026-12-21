import { useHost, type ApiClient } from "@getaudits/host-contract";
import { useMemo } from "react";
import { createClient, type Client as CopilotClient } from "./generated/copilot/client";

/**
 * Placeholder origin for the generated client. Requests never go to it: `hostFetch` strips it and
 * hands the path to the host, which adds the token and the access grant (ADR-005). The remote
 * never reads a token.
 */
export const HOST_ORIGIN = "https://host.getaudits.invalid";
export const PREFIX = "/api/copilot/";

/** A fetch that sends the generated client's requests, under `prefix` only, through the host. */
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

export type { CopilotClient };

/** The copilot service client. Pass it as `client` to every generated copilot SDK call. */
export function useCopilotClient(): CopilotClient {
  const { apiClient } = useHost();
  return useMemo(() => createClient({ baseUrl: HOST_ORIGIN, fetch: hostFetch(apiClient, PREFIX) }), [apiClient]);
}
