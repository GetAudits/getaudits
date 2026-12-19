import type { ActionsClient } from "../api/client";
import { unwrap } from "../api/errors";
import { reviewListApiActionsExtensionsGet } from "../api/generated/actions/sdk.gen";
import type { ExtensionOut, ExtensionPage } from "../api/generated/actions/types.gen";

export type { ExtensionOut, ExtensionPage };

export type ReviewTab = "all" | "pending" | "approved" | "rejected";

export const REVIEW_TABS: { key: ReviewTab; label: string }[] = [
  { key: "all", label: "All" },
  { key: "pending", label: "Pending review" },
  { key: "approved", label: "Approved" },
  { key: "rejected", label: "Rejected" },
];

export const EXTENSION_STATUS: Record<ExtensionOut["status"], string> = {
  pending: "Pending review",
  approved: "Approved",
  rejected: "Rejected",
};

export type ReviewQuery = { tab: ReviewTab; search: string; page: number; size: number };

export const INITIAL_REVIEW: ReviewQuery = { tab: "pending", search: "", page: 1, size: 25 };

/** Requests in scope by tab, with search over number, title, people and reason (FR-006-13). */
export function listRequests(client: ActionsClient, q: ReviewQuery, signal: AbortSignal): Promise<ExtensionPage> {
  return unwrap(
    reviewListApiActionsExtensionsGet({
      client,
      signal,
      query: { tab: q.tab, search: q.search || undefined, page: q.page, size: q.size },
    }),
  );
}
