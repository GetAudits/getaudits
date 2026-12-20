import { useHost, type ApiClient } from "@getaudits/host-contract";
import { useMemo } from "react";
import { createClient as createFormsClient, type Client as FormsClient } from "./generated/forms/client";
import { createClient as createPlatformClient, type Client as PlatformClient } from "./generated/platform/client";
import { createClient as createWorkflowsClient, type Client as WorkflowsClient } from "./generated/workflows/client";

/**
 * Placeholder origin for the generated clients. Requests never go to it: `hostFetch` strips it
 * and hands the path to the host, which adds the token and, for the workflows and forms
 * services, the access grant (ADR-005). The remote never reads a token.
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

export type { FormsClient, PlatformClient, WorkflowsClient };

function useClient<C>(create: (config: { baseUrl: string; fetch: typeof fetch }) => C, prefix: string): C {
  const { apiClient } = useHost();
  return useMemo(() => create({ baseUrl: HOST_ORIGIN, fetch: hostFetch(apiClient, prefix) }), [apiClient, create, prefix]);
}

/** The workflows service client. Pass it as `client` to every generated workflows SDK call. */
export function useWorkflowsClient(): WorkflowsClient {
  return useClient(createWorkflowsClient, "/api/workflows/");
}

/** The platform client: the workflow picks (companies, locations, people, roles, departments). */
export function usePlatformClient(): PlatformClient {
  return useClient(createPlatformClient, "/api/platform/");
}

/** The forms client: published checklists, for a workflow's checklist scope. */
export function useFormsClient(): FormsClient {
  return useClient(createFormsClient, "/api/forms/");
}
