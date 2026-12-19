import { unwrap } from "../api/errors";
import type { Client } from "../api/generated/client";
import {
  archiveDepartmentApiPlatformDepartmentsDepartmentIdArchivePost,
  createDepartmentApiPlatformDepartmentsPost,
  departmentIconsApiPlatformDepartmentsIconsGet,
  listDepartmentsApiPlatformDepartmentsGet,
  restoreDepartmentApiPlatformDepartmentsDepartmentIdRestorePost,
  updateDepartmentApiPlatformDepartmentsDepartmentIdPut,
} from "../api/generated/sdk.gen";
import type { DepartmentIn, DepartmentOut, PageDepartmentOut } from "../api/generated/types.gen";

export type { DepartmentIn, DepartmentOut };

export type DepartmentQuery = { page: number; size: number; search: string; tag: string; archived: boolean };
export const DEFAULT_DEPARTMENT_QUERY: DepartmentQuery = { page: 1, size: 25, search: "", tag: "", archived: false };

export function listDepartments(client: Client, q: DepartmentQuery, signal?: AbortSignal): Promise<PageDepartmentOut> {
  return unwrap(
    listDepartmentsApiPlatformDepartmentsGet({
      client,
      signal,
      query: {
        page: q.page,
        size: q.size,
        search: q.search || undefined,
        tag: q.tag || undefined,
        status: q.archived ? 2 : 1,
      },
    }),
  );
}

export const departmentIcons = (client: Client) => unwrap(departmentIconsApiPlatformDepartmentsIconsGet({ client }));

export const createDepartment = (client: Client, body: DepartmentIn) =>
  unwrap(createDepartmentApiPlatformDepartmentsPost({ client, body }));

export const updateDepartment = (client: Client, id: string, body: DepartmentIn) =>
  unwrap(updateDepartmentApiPlatformDepartmentsDepartmentIdPut({ client, path: { department_id: id }, body }));

export const setDepartmentArchived = (client: Client, id: string, archived: boolean) =>
  unwrap(
    archived
      ? archiveDepartmentApiPlatformDepartmentsDepartmentIdArchivePost({ client, path: { department_id: id } })
      : restoreDepartmentApiPlatformDepartmentsDepartmentIdRestorePost({ client, path: { department_id: id } }),
  );
