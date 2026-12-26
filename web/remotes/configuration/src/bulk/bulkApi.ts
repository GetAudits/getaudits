import { unwrap } from "../api/errors";
import type { Client } from "../api/generated/client";
import {
  applyChangeApiPlatformBulkChangeIdApplyPost,
  checkLocationsApiPlatformBulkLocationsCheckPost,
  checkUsersApiPlatformBulkUsersCheckPost,
  listChangesApiPlatformBulkGet,
  listItemsApiPlatformBulkChangeIdItemsGet,
  undoChangeApiPlatformBulkChangeIdUndoPost,
} from "../api/generated/sdk.gen";
import type {
  BulkChangeOut,
  BulkItemOut,
  LocationChange,
  LocationMatch,
  PageBulkChangeOut,
  PageBulkItemOut,
  UserChange,
  UserMatch,
} from "../api/generated/types.gen";

export type { BulkChangeOut, BulkItemOut, LocationChange, LocationMatch, UserChange, UserMatch };
export type ItemState = BulkItemOut["state"];

/** The most records one change covers (FR-032-06); the server checks it too. */
export const MOST = 500;

/** Which records a change is for: the ticked ones, or everything the list's filters match. */
export type Target<M> = { ids: string[] } | { match: M };

export function checkLocations(client: Client, target: Target<LocationMatch>, change: LocationChange): Promise<BulkChangeOut> {
  return unwrap(checkLocationsApiPlatformBulkLocationsCheckPost({ client, body: { ...target, change } }));
}

export function checkUsers(client: Client, target: Target<UserMatch>, change: UserChange): Promise<BulkChangeOut> {
  return unwrap(checkUsersApiPlatformBulkUsersCheckPost({ client, body: { ...target, change } }));
}

export function applyChange(client: Client, id: string): Promise<BulkChangeOut> {
  return unwrap(applyChangeApiPlatformBulkChangeIdApplyPost({ client, path: { change_id: id } }));
}

export function undoChange(client: Client, id: string): Promise<BulkChangeOut> {
  return unwrap(undoChangeApiPlatformBulkChangeIdUndoPost({ client, path: { change_id: id } }));
}

export function listChanges(client: Client, q: { page: number; size: number }, signal?: AbortSignal): Promise<PageBulkChangeOut> {
  return unwrap(listChangesApiPlatformBulkGet({ client, signal, query: q }));
}

export function listItems(
  client: Client,
  id: string,
  q: { state: ItemState | ""; page: number; size: number },
  signal?: AbortSignal,
): Promise<PageBulkItemOut> {
  return unwrap(
    listItemsApiPlatformBulkChangeIdItemsGet({
      client,
      signal,
      path: { change_id: id },
      query: { page: q.page, size: q.size, state: q.state ? [q.state] : undefined },
    }),
  );
}

/** "3 locations", "1 person". */
export function counted(kind: BulkChangeOut["kind"], n: number): string {
  const [one, many] = kind === "location" ? ["location", "locations"] : ["person", "people"];
  return `${n} ${n === 1 ? one : many}`;
}
