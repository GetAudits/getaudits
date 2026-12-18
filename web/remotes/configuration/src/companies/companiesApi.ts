import { unwrap } from "../api/errors";
import type { Client } from "../api/generated/client";
import {
  archiveCompanyApiPlatformCompaniesCompanyIdArchivePost,
  createCompanyApiPlatformCompaniesPost,
  listCompaniesApiPlatformCompaniesGet,
  updateCompanyApiPlatformCompaniesCompanyIdPut,
} from "../api/generated/sdk.gen";
import type { CompanyIn, CompanyOut, PageCompanyOut } from "../api/generated/types.gen";

export type { CompanyIn, CompanyOut, PageCompanyOut };

/** Company status values from the platform service. */
export const COMPANY_STATUS = { active: 1, archived: 2 } as const;

export type CompanyQuery = {
  page: number;
  size: number;
  search: string;
  code: string;
  /** Lists archived companies instead of active ones. */
  archived: boolean;
};

export const DEFAULT_COMPANY_QUERY: CompanyQuery = { page: 1, size: 20, search: "", code: "", archived: false };

export function listCompanies(client: Client, q: CompanyQuery, signal?: AbortSignal): Promise<PageCompanyOut> {
  return unwrap(
    listCompaniesApiPlatformCompaniesGet({
      client,
      signal,
      query: {
        page: q.page,
        size: q.size,
        search: q.search || undefined,
        code: q.code || undefined,
        status: q.archived ? COMPANY_STATUS.archived : COMPANY_STATUS.active,
      },
    }),
  );
}

export function createCompany(client: Client, body: CompanyIn): Promise<CompanyOut> {
  return unwrap(createCompanyApiPlatformCompaniesPost({ client, body }));
}

export function updateCompany(client: Client, id: string, body: CompanyIn): Promise<CompanyOut> {
  return unwrap(updateCompanyApiPlatformCompaniesCompanyIdPut({ client, path: { company_id: id }, body }));
}

export function archiveCompany(client: Client, id: string): Promise<CompanyOut> {
  return unwrap(archiveCompanyApiPlatformCompaniesCompanyIdArchivePost({ client, path: { company_id: id } }));
}
