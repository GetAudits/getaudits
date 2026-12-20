import type { ApiClient } from "@getaudits/host-contract";
import { ApiFailure, toProblem } from "./errors";

/**
 * Calls to the analytics service go through the host's API client, which adds the token, the
 * company and the access grant (ADR-005); the remote never reads a token. Filter parameters are
 * read from the query by the service, so they are not in the OpenAPI file: responses are typed
 * from the generated types and the query is passed as built by `apiQuery`.
 */
export const ANALYTICS_API = "/api/analytics";

export async function analyticsFetch<T>(
  apiClient: ApiClient,
  path: string,
  init: { query?: string; method?: string; body?: unknown; signal?: AbortSignal } = {},
): Promise<T> {
  const { query = "", method = "GET", body, signal } = init;
  let res: Response;
  try {
    res = await apiClient.fetch(`${ANALYTICS_API}${path}${query}`, {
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
