import type { ApiClient } from "@getaudits/host-contract";
import { ApiFailure, toProblem } from "../api/errors";

/**
 * Fetch a file from the notifications service through the host (which adds the token and access
 * grant) and save it with the browser's download. Used for the delivery log CSV, which the
 * generated client would read as text.
 */
export async function downloadFrom(
  apiClient: ApiClient,
  path: string,
  fileName: string,
  init: RequestInit = {},
): Promise<void> {
  const blob = await fetchBlob(apiClient, path, init);
  saveBlob(blob, fileName);
}

export async function fetchBlob(apiClient: ApiClient, path: string, init: RequestInit = {}): Promise<Blob> {
  let res: Response;
  try {
    res = await apiClient.fetch(path, init);
  } catch {
    throw new ApiFailure({
      status: 0,
      code: "network_error",
      message: "Could not reach the server. Check your connection and try again.",
      fieldErrors: {},
    });
  }
  if (!res.ok) {
    let body: unknown = null;
    try {
      body = await res.json();
    } catch {
      body = null;
    }
    throw new ApiFailure(toProblem(body, res));
  }
  return res.blob();
}

export function saveBlob(blob: Blob, fileName: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = fileName;
  a.rel = "noopener";
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30_000);
}

/** A query string from the set values only. */
export function queryOf(values: Record<string, string | null | undefined>): string {
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(values)) if (v) params.set(k, v);
  const text = params.toString();
  return text ? `?${text}` : "";
}
