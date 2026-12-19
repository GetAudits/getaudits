import { unwrap } from "../api/errors";
import type { Client } from "../api/generated/client";
import {
  archiveAssociationApiPlatformAssociationsAssociationIdArchivePost,
  createAssociationApiPlatformAssociationsPost,
  listAssociationsApiPlatformAssociationsGet,
  restoreAssociationApiPlatformAssociationsAssociationIdRestorePost,
  updateAssociationApiPlatformAssociationsAssociationIdPut,
} from "../api/generated/sdk.gen";
import type { AssociationIn, AssociationOut, PageAssociationOut } from "../api/generated/types.gen";

export type { AssociationIn, AssociationOut };
export type AppliesTo = NonNullable<AssociationIn["appliesTo"]>;

export const APPLIES_TO: { value: AppliesTo; label: string }[] = [
  { value: "locations", label: "Checklists and locations" },
  { value: "custom_fields", label: "Checklists and custom fields" },
  { value: "all", label: "Checklists, locations and custom fields" },
];
export const APPLIES_LABEL: Record<string, string> = Object.fromEntries(APPLIES_TO.map((a) => [a.value, a.label]));

/** "" means any. */
export type AssociationQuery = {
  page: number;
  size: number;
  search: string;
  companyId: string;
  locationId: string;
  customFieldId: string;
  appliesTo: "" | AppliesTo;
  archived: boolean;
  /** Associations reaching this checklist: by id, or through its departments or tags. */
  checklistId: string;
  checklistDepartmentIds: string[];
  checklistTagIds: string[];
};
export const DEFAULT_ASSOCIATION_QUERY: AssociationQuery = {
  page: 1,
  size: 25,
  search: "",
  companyId: "",
  locationId: "",
  customFieldId: "",
  appliesTo: "",
  archived: false,
  checklistId: "",
  checklistDepartmentIds: [],
  checklistTagIds: [],
};

export function listAssociations(client: Client, q: AssociationQuery, signal?: AbortSignal): Promise<PageAssociationOut> {
  return unwrap(
    listAssociationsApiPlatformAssociationsGet({
      client,
      signal,
      query: {
        page: q.page,
        size: q.size,
        search: q.search || undefined,
        companyId: q.companyId || undefined,
        locationId: q.locationId || undefined,
        customFieldId: q.customFieldId || undefined,
        appliesTo: q.appliesTo || undefined,
        checklistId: q.checklistId || undefined,
        checklistDepartmentId: q.checklistId && q.checklistDepartmentIds.length ? q.checklistDepartmentIds : undefined,
        checklistTagId: q.checklistId && q.checklistTagIds.length ? q.checklistTagIds : undefined,
        status: q.archived ? 2 : 1,
      },
    }),
  );
}

export const createAssociation = (client: Client, body: AssociationIn) =>
  unwrap(createAssociationApiPlatformAssociationsPost({ client, body }));

export const updateAssociation = (client: Client, id: string, body: AssociationIn) =>
  unwrap(updateAssociationApiPlatformAssociationsAssociationIdPut({ client, path: { association_id: id }, body }));

export const setAssociationArchived = (client: Client, id: string, archived: boolean) =>
  unwrap(
    archived
      ? archiveAssociationApiPlatformAssociationsAssociationIdArchivePost({ client, path: { association_id: id } })
      : restoreAssociationApiPlatformAssociationsAssociationIdRestorePost({ client, path: { association_id: id } }),
  );
