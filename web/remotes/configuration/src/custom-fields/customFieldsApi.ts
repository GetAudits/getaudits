import { unwrap } from "../api/errors";
import type { Client } from "../api/generated/client";
import {
  archiveCustomFieldApiPlatformCustomFieldsFieldIdArchivePost,
  createCustomFieldApiPlatformCustomFieldsPost,
  listCustomFieldsApiPlatformCustomFieldsGet,
  restoreCustomFieldApiPlatformCustomFieldsFieldIdRestorePost,
  updateCustomFieldApiPlatformCustomFieldsFieldIdPut,
} from "../api/generated/sdk.gen";
import type { CustomFieldIn, CustomFieldOut, PageCustomFieldOut } from "../api/generated/types.gen";

export type { CustomFieldIn, CustomFieldOut };
export type FieldType = CustomFieldIn["fieldType"];

export const FIELD_TYPES: { value: FieldType; label: string }[] = [
  { value: "text", label: "Text" },
  { value: "number", label: "Number" },
  { value: "email", label: "Email" },
  { value: "single_choice", label: "List, single choice" },
  { value: "multi_choice", label: "List, multiple choice" },
];
export const TYPE_LABEL: Record<string, string> = Object.fromEntries(FIELD_TYPES.map((t) => [t.value, t.label]));
export const isChoice = (t: string) => t === "single_choice" || t === "multi_choice";

/** "" means any. */
export type CustomFieldQuery = {
  page: number;
  size: number;
  search: string;
  fieldType: "" | FieldType;
  mandatory: "" | "true" | "false";
  showInApp: "" | "true" | "false";
  archived: boolean;
  /** Fields this association asks; "" means any. */
  associationId: string;
};
export const DEFAULT_CUSTOM_FIELD_QUERY: CustomFieldQuery = {
  page: 1,
  size: 25,
  search: "",
  fieldType: "",
  mandatory: "",
  showInApp: "",
  archived: false,
  associationId: "",
};

const flag = (v: "" | "true" | "false") => (v === "" ? undefined : v === "true");

export function listCustomFields(client: Client, q: CustomFieldQuery, signal?: AbortSignal): Promise<PageCustomFieldOut> {
  return unwrap(
    listCustomFieldsApiPlatformCustomFieldsGet({
      client,
      signal,
      query: {
        page: q.page,
        size: q.size,
        search: q.search || undefined,
        fieldType: q.fieldType || undefined,
        mandatory: flag(q.mandatory),
        showInApp: flag(q.showInApp),
        associationId: q.associationId || undefined,
        status: q.archived ? 2 : 1,
      },
    }),
  );
}

export const createCustomField = (client: Client, body: CustomFieldIn) =>
  unwrap(createCustomFieldApiPlatformCustomFieldsPost({ client, body }));

export const updateCustomField = (client: Client, id: string, body: CustomFieldIn) =>
  unwrap(updateCustomFieldApiPlatformCustomFieldsFieldIdPut({ client, path: { field_id: id }, body }));

export const setCustomFieldArchived = (client: Client, id: string, archived: boolean) =>
  unwrap(
    archived
      ? archiveCustomFieldApiPlatformCustomFieldsFieldIdArchivePost({ client, path: { field_id: id } })
      : restoreCustomFieldApiPlatformCustomFieldsFieldIdRestorePost({ client, path: { field_id: id } }),
  );
