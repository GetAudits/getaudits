import { useHost } from "@getaudits/host-contract";
import { useEffect, useMemo, useState } from "react";
import { usePlatformClient } from "../api/client";
import { HOST_ORIGIN } from "../api/client";
import { isAbort, problemOf, unwrap } from "../api/errors";
import { createClient, type Client as FormsClient } from "../api/forms/generated/client";
import {
  bulkApiFormsChecklistsBulkPost,
  getChecklistApiFormsChecklistsChecklistIdGet,
  listChecklistsApiFormsChecklistsGet,
  updateChecklistApiFormsChecklistsChecklistIdPut,
} from "../api/forms/generated/sdk.gen";
import type { BulkOut, ChecklistOut, PageChecklistOut } from "../api/forms/generated/types.gen";
import { listCategoriesApiPlatformTagCategoriesGet } from "../api/generated/sdk.gen";

export type { ChecklistOut };
export type Named = { id: string; name: string };

const FORMS_PREFIX = "/api/forms/";

/**
 * The forms service client (002 plan A17, A18). Requests go through the host, which adds the
 * token, the company and the access grant; only `/api/forms/` paths are allowed.
 */
export function useFormsClient(): FormsClient {
  const { apiClient } = useHost();
  return useMemo(
    () =>
      createClient({
        baseUrl: HOST_ORIGIN,
        fetch: async (input: RequestInfo | URL, init?: RequestInit) => {
          const request = input instanceof Request ? input : new Request(input, init);
          const url = new URL(request.url);
          if (url.origin !== HOST_ORIGIN || !url.pathname.startsWith(FORMS_PREFIX)) {
            throw new Error(`The forms client only calls ${FORMS_PREFIX} through the host, not ${url.href}`);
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

export type ChecklistQuery = { search?: string; department?: string; tag?: string; page?: number; size?: number };

export function listChecklists(client: FormsClient, q: ChecklistQuery, signal?: AbortSignal): Promise<PageChecklistOut> {
  return unwrap(
    listChecklistsApiFormsChecklistsGet({
      client,
      signal,
      query: {
        page: q.page ?? 1,
        size: q.size ?? 25,
        search: q.search || undefined,
        department: q.department || undefined,
        tag: q.tag || undefined,
        sort: "name",
      },
    }),
  );
}

export const getChecklist = (client: FormsClient, id: string, signal?: AbortSignal) =>
  unwrap(getChecklistApiFormsChecklistsChecklistIdGet({ client, signal, path: { checklist_id: id } }));

/** Adds a department to each checklist; each is done or refused on its own (FR-003-04). */
export const addToDepartment = (client: FormsClient, ids: string[], departmentId: string): Promise<BulkOut> =>
  unwrap(bulkApiFormsChecklistsBulkPost({ client, body: { action: "assign_department", ids, departmentId } }));

/** Takes a department off one checklist, keeping its other details. */
export const removeFromDepartment = (client: FormsClient, checklist: ChecklistOut, departmentId: string) =>
  unwrap(
    updateChecklistApiFormsChecklistsChecklistIdPut({
      client,
      path: { checklist_id: checklist.id },
      body: {
        name: checklist.name,
        description: checklist.description,
        tagIds: checklist.tagIds,
        departmentIds: checklist.departmentIds.filter((d) => d !== departmentId),
      },
    }),
  );

/** Number of checklists the caller can see with the filter, or null while unknown. */
export async function countChecklists(client: FormsClient, q: ChecklistQuery, signal?: AbortSignal): Promise<number> {
  const page = await listChecklists(client, { ...q, page: 1, size: 1 }, signal);
  return page.total;
}

/** Names of checklists by id; ones the caller cannot read are named as such. */
export function useChecklistNames(ids: string[]): Record<string, string> {
  const client = useFormsClient();
  const [names, setNames] = useState<Record<string, string>>({});
  const key = ids.join(",");
  useEffect(() => {
    const missing = ids.filter((id) => !(id in names));
    if (!missing.length) return;
    const abort = new AbortController();
    Promise.all(
      missing.map((id) =>
        getChecklist(client, id, abort.signal).then(
          (c) => [id, c.name] as const,
          (err: unknown) => {
            if (isAbort(err)) throw err;
            return [id, "Archived or unavailable checklist"] as const;
          },
        ),
      ),
    ).then(
      (pairs) => setNames((n) => ({ ...n, ...Object.fromEntries(pairs) })),
      () => undefined,
    );
    return () => abort.abort();
  }, [client, key, names]);
  return names;
}

export type TagChoice = { id: string; label: string; active: boolean };

/** Catalogue tags with their ids, for selections by tag (plan A18); archived ones are marked. */
export function useTagCatalogue(): { tags: TagChoice[] | null; error: string | null } {
  const client = usePlatformClient();
  const [tags, setTags] = useState<TagChoice[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const abort = new AbortController();
    unwrap(listCategoriesApiPlatformTagCategoriesGet({ client, signal: abort.signal, query: { include_archived: true } }))
      .then((categories) =>
        setTags(
          categories
            .flatMap((c) => c.tags.map((t) => ({ id: t.id, label: t.label, active: t.status === 1 && c.status === 1 })))
            .sort((a, b) => a.label.localeCompare(b.label)),
        ),
      )
      .catch((err: unknown) => {
        if (!abort.signal.aborted) setError(problemOf(err).message);
      });
    return () => abort.abort();
  }, [client]);
  return { tags, error };
}

const COUNT_PAGES = 10;

/**
 * Checklists per catalogue tag id, among the checklists the caller can see (plan A19). Pages
 * through at most 1,000 checklists; `capped` says the counts stopped there. Null until loaded,
 * and when the caller cannot read checklists.
 */
export function useChecklistTagCounts(enabled: boolean): { counts: Record<string, number> | null; capped: boolean } {
  const client = useFormsClient();
  const [state, setState] = useState<{ counts: Record<string, number> | null; capped: boolean }>({
    counts: null,
    capped: false,
  });
  useEffect(() => {
    if (!enabled) return;
    const abort = new AbortController();
    (async () => {
      const counts: Record<string, number> = {};
      let page = 1;
      let seen = 0;
      let total = 0;
      do {
        const result = await listChecklists(client, { page, size: 100 }, abort.signal);
        total = result.total;
        for (const c of result.items) for (const t of c.tagIds) counts[t] = (counts[t] ?? 0) + 1;
        seen += result.items.length;
        page += 1;
      } while (seen < total && page <= COUNT_PAGES);
      setState({ counts, capped: seen < total });
    })().catch(() => undefined); // counts stay unknown; the rest of the screen works
    return () => abort.abort();
  }, [client, enabled]);
  return state;
}
