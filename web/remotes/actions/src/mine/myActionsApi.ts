import type { ActionsClient } from "../api/client";
import { unwrap } from "../api/errors";
import { listActionsApiActionsActionsGet } from "../api/generated/actions/sdk.gen";
import type { ListActionsApiActionsActionsGetData, PageActionOut } from "../api/generated/actions/types.gen";

export type MineTab = "todo" | "closed";

export const MINE_TABS: { key: MineTab; label: string }[] = [
  { key: "todo", label: "To do" },
  { key: "closed", label: "Closed" },
];

export type MineQuery = { tab: MineTab; search: string; page: number; size: number };

export const INITIAL_MINE: MineQuery = { tab: "todo", search: "", page: 1, size: 25 };

type ServerQuery = NonNullable<ListActionsApiActionsActionsGetData["query"]>;

/**
 * Actions assigned to the caller (FR-006-18). To do holds everything still to be worked or
 * reviewed, soonest due first; Closed holds finished ones, latest closed first.
 */
export function mineToServer(q: MineQuery): ServerQuery {
  const base = { assignment: "mine" as const, page: q.page, size: q.size, search: q.search || undefined };
  return q.tab === "todo"
    ? { ...base, status: ["open", "in_progress", "submitted", "rejected"], sort: "dueAt", direction: "asc" }
    : { ...base, status: ["closed"], sort: "closedAt", direction: "desc" };
}

export function listMine(client: ActionsClient, q: MineQuery, signal: AbortSignal): Promise<PageActionOut> {
  return unwrap(listActionsApiActionsActionsGet({ client, signal, query: mineToServer(q) }));
}
