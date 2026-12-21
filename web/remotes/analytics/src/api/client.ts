import type { ApiClient } from "@getaudits/host-contract";
import { ApiFailure, toProblem } from "./errors";

/**
 * Calls to the analytics service go through the host's API client, which adds the token, the
 * company and the access grant (ADR-005); the remote never reads a token. Filter parameters are
 * read from the query by the service, so they are not in the OpenAPI file: responses are typed
 * from the generated types and the query is passed as built by `apiQuery`.
 */
export const ANALYTICS_API = "/api/analytics";
/** The copilot service, for the management view's AI insights tab (010 T12). */
export const COPILOT_API = "/api/copilot";

type FetchInit = { query?: string; method?: string; body?: unknown; signal?: AbortSignal };

export function analyticsFetch<T>(apiClient: ApiClient, path: string, init: FetchInit = {}): Promise<T> {
  return serviceFetch<T>(apiClient, `${ANALYTICS_API}${path}`, init);
}

export function copilotFetch<T>(apiClient: ApiClient, path: string, init: FetchInit = {}): Promise<T> {
  return serviceFetch<T>(apiClient, `${COPILOT_API}${path}`, init);
}

async function serviceFetch<T>(apiClient: ApiClient, url: string, init: FetchInit): Promise<T> {
  const { query = "", method = "GET", body, signal } = init;
  let res: Response;
  try {
    res = await apiClient.fetch(`${url}${query}`, {
      method,
      signal,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiFailure({
      status: 0,
      code: "network_error",
      message: "Could not reach the server. Check your connection and try again.",
      fieldErrors: {},
    });
  }
  let parsed: unknown = null;
  try {
    parsed = await res.json();
  } catch {
    parsed = null;
  }
  if (!res.ok) throw new ApiFailure(toProblem(parsed, res));
  return parsed as T;
}
