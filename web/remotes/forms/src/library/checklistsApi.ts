import type { FormsClient } from "../api/client";
import { unwrap } from "../api/errors";
import {
  archiveChecklistApiFormsChecklistsChecklistIdArchivePost,
  bulkApiFormsChecklistsBulkPost,
  createChecklistApiFormsChecklistsPost,
  duplicateChecklistApiFormsChecklistsChecklistIdDuplicatePost,
  getDraftApiFormsChecklistsChecklistIdDraftGet,
  listChecklistsApiFormsChecklistsGet,
  restoreChecklistApiFormsChecklistsChecklistIdRestorePost,
  updateChecklistApiFormsChecklistsChecklistIdPut,
} from "../api/generated/forms/sdk.gen";
import type { BulkIn, BulkOut, ChecklistIn, ChecklistOut, DraftOut, PageChecklistOut } from "../api/generated/forms/types.gen";

export type { BulkIn, BulkOut, ChecklistIn, ChecklistOut, DraftOut };

export type Sort = "updated" | "name" | "used";
export type StatusFilter = "" | "draft" | "published" | "changes";

export type ChecklistQuery = {
  page: number;
  size: number;
  search: string;
  status: StatusFilter;
  department: string;
  tag: string;
  mine: boolean;
  archived: boolean;
  sort: Sort;
};

export const DEFAULT_QUERY: ChecklistQuery = {
  page: 1,
  size: 24,
  search: "",
  status: "",
  department: "",
  tag: "",
  mine: false,
  archived: false,
  sort: "updated",
};

export const STATUS_LABEL: Record<ChecklistOut["status"], string> = {
  draft: "Draft",
  published: "Published",
  changes: "Published with changes",
};

export function listChecklists(
  client: FormsClient,
  q: ChecklistQuery,
  userId: string,
  signal?: AbortSignal,
): Promise<PageChecklistOut> {
  return unwrap(
    listChecklistsApiFormsChecklistsGet({
      client,
      signal,
      query: {
        page: q.page,
        size: q.size,
        search: q.search || undefined,
        status: q.status || undefined,
        department: q.department || undefined,
        tag: q.tag || undefined,
        owner: q.mine ? userId : undefined,
        archived: q.archived,
        sort: q.sort,
      },
    }),
  );
}

export const createChecklist = (client: FormsClient, body: ChecklistIn) =>
  unwrap(createChecklistApiFormsChecklistsPost({ client, body }));

export const updateChecklist = (client: FormsClient, id: string, body: ChecklistIn) =>
  unwrap(updateChecklistApiFormsChecklistsChecklistIdPut({ client, path: { checklist_id: id }, body }));

export const duplicateChecklist = (client: FormsClient, id: string) =>
  unwrap(duplicateChecklistApiFormsChecklistsChecklistIdDuplicatePost({ client, path: { checklist_id: id } }));

export const setArchived = (client: FormsClient, id: string, archived: boolean) =>
  unwrap(
    archived
      ? archiveChecklistApiFormsChecklistsChecklistIdArchivePost({ client, path: { checklist_id: id } })
      : restoreChecklistApiFormsChecklistsChecklistIdRestorePost({ client, path: { checklist_id: id } }),
  );

export const bulkAction = (client: FormsClient, body: BulkIn) =>
  unwrap(bulkApiFormsChecklistsBulkPost({ client, body }));

export const getDraft = (client: FormsClient, id: string, signal?: AbortSignal) =>
  unwrap(getDraftApiFormsChecklistsChecklistIdDraftGet({ client, signal, path: { checklist_id: id } }));
