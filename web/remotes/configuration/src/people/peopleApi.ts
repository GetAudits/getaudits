import { useHost } from "@getaudits/host-contract";
import { useMemo } from "react";
import { createClient, type Client as AuditsClient } from "../api/audits/generated/client";
import {
  addGroupApiAuditsGroupAuditsPost,
  addPersonApiAuditsPeopleSeenPost,
  archiveGroupApiAuditsGroupAuditsGroupIdArchivePost,
  archivePersonApiAuditsPeopleSeenPersonIdArchivePost,
  editGroupApiAuditsGroupAuditsGroupIdPut,
  editPersonApiAuditsPeopleSeenPersonIdPut,
  listGroupsApiAuditsGroupAuditsGet,
  listPeopleApiAuditsPeopleSeenGet,
  restoreGroupApiAuditsGroupAuditsGroupIdRestorePost,
  restorePersonApiAuditsPeopleSeenPersonIdRestorePost,
} from "../api/audits/generated/sdk.gen";
import type {
  GroupAuditIn,
  GroupAuditOut,
  GroupChecklist,
  PersonSeenIn,
  PersonSeenOut,
} from "../api/audits/generated/types.gen";
import { HOST_ORIGIN } from "../api/client";
import { unwrap } from "../api/errors";

export type { GroupAuditIn, GroupAuditOut, GroupChecklist, PersonSeenIn, PersonSeenOut };

const AUDITS_PREFIX = "/api/audits/";

/**
 * The audits service client for people seen and group audits (009 T22). Requests go through the
 * host, which adds the token, the company and the access grant; only `/api/audits/` paths are
 * allowed.
 */
export function useAuditsClient(): AuditsClient {
  const { apiClient } = useHost();
  return useMemo(
    () =>
      createClient({
        baseUrl: HOST_ORIGIN,
        fetch: async (input: RequestInfo | URL, init?: RequestInit) => {
          const request = input instanceof Request ? input : new Request(input, init);
          const url = new URL(request.url);
          if (url.origin !== HOST_ORIGIN || !url.pathname.startsWith(AUDITS_PREFIX)) {
            throw new Error(`The audits client only calls ${AUDITS_PREFIX} through the host, not ${url.href}`);
          }
          const method = request.method.toUpperCase();
          const body = method === "GET" || method === "HEAD" ? undefined : await request.text();
          return apiClient.fetch(`${url.pathname}${url.search}`, {
            method,
            headers: request.headers,
            body: body === "" ? undefined : body,
            signal: request.signal,
          });
        },
      }),
    [apiClient],
  );
}

/** "All locations" when the list is empty (empty means no restriction), else a count. */
export const locationsText = (ids: readonly string[]) =>
  ids.length === 0 ? "All locations" : ids.length === 1 ? "1 location" : `${ids.length} locations`;

export type ListQuery = { page: number; size: number; search: string; archived: boolean };
export const DEFAULT_LIST_QUERY: ListQuery = { page: 1, size: 25, search: "", archived: false };

const listParams = (q: ListQuery) => ({
  page: q.page,
  size: q.size,
  search: q.search || undefined,
  status: q.archived ? ("archived" as const) : ("active" as const),
});

export const listPeople = (client: AuditsClient, q: ListQuery, signal?: AbortSignal) =>
  unwrap(listPeopleApiAuditsPeopleSeenGet({ client, signal, query: listParams(q) }));

export const createPerson = (client: AuditsClient, body: PersonSeenIn) =>
  unwrap(addPersonApiAuditsPeopleSeenPost({ client, body }));

export const updatePerson = (client: AuditsClient, id: string, body: PersonSeenIn) =>
  unwrap(editPersonApiAuditsPeopleSeenPersonIdPut({ client, path: { person_id: id }, body }));

export const setPersonArchived = (client: AuditsClient, id: string, archived: boolean) =>
  unwrap(
    archived
      ? archivePersonApiAuditsPeopleSeenPersonIdArchivePost({ client, path: { person_id: id } })
      : restorePersonApiAuditsPeopleSeenPersonIdRestorePost({ client, path: { person_id: id } }),
  );

export const listGroups = (client: AuditsClient, q: ListQuery, signal?: AbortSignal) =>
  unwrap(listGroupsApiAuditsGroupAuditsGet({ client, signal, query: listParams(q) }));

export const createGroup = (client: AuditsClient, body: GroupAuditIn) =>
  unwrap(addGroupApiAuditsGroupAuditsPost({ client, body }));

export const updateGroup = (client: AuditsClient, id: string, body: GroupAuditIn) =>
  unwrap(editGroupApiAuditsGroupAuditsGroupIdPut({ client, path: { group_id: id }, body }));

export const setGroupArchived = (client: AuditsClient, id: string, archived: boolean) =>
  unwrap(
    archived
      ? archiveGroupApiAuditsGroupAuditsGroupIdArchivePost({ client, path: { group_id: id } })
      : restoreGroupApiAuditsGroupAuditsGroupIdRestorePost({ client, path: { group_id: id } }),
  );
