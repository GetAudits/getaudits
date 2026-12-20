import type { ApiClient } from "@getaudits/host-contract";
import { ANALYTICS_API } from "../api/client";
import { ApiFailure, toProblem } from "../api/errors";

/**
 * Downloads a CSV the analytics service builds (it is already made safe for spreadsheets and
 * starts with a byte order mark) and saves it as `fileName`.
 */
export async function saveCsv(apiClient: ApiClient, path: string, query: string, fileName: string): Promise<void> {
  let res: Response;
  try {
    res = await apiClient.fetch(`${ANALYTICS_API}${path}${query}`, { method: "GET" });
  } catch {
    throw new ApiFailure({
      status: 0,
      code: "network_error",
      message: "Could not reach the server. Check your connection and try again.",
      fieldErrors: {},
    });
  }
  if (!res.ok) {
    let parsed: unknown = null;
    try {
      parsed = await res.json();
    } catch {
      parsed = null;
    }
    throw new ApiFailure(toProblem(parsed, res));
  }
  // The bytes as sent, so the byte order mark spreadsheets use to detect UTF-8 is kept
  // (`res.text()` would drop it; CodeAnt review, PR #366).
  const bytes = await res.arrayBuffer();
  const url = URL.createObjectURL(new Blob([bytes], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
