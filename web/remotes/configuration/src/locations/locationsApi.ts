import { unwrap } from "../api/errors";
import type { Client } from "../api/generated/client";
import {
  archiveLocationApiPlatformLocationsLocationIdArchivePost,
  createLocationApiPlatformLocationsPost,
  listHierarchyNodesApiPlatformHierarchyNodesGet,
  listLocationsApiPlatformLocationsGet,
  updateLocationApiPlatformLocationsLocationIdPut,
} from "../api/generated/sdk.gen";
import type { HierarchyNodeOut, LocationIn, LocationOut, PageLocationOut } from "../api/generated/types.gen";

export type { HierarchyNodeOut, LocationIn, LocationOut, PageLocationOut };

/** Location status values from the platform service. */
export const LOCATION_STATUS = { active: 1, archived: 2 } as const;

export type LocationQuery = {
  page: number;
  size: number;
  search: string;
  code: string;
  tag: string;
  /** Lists archived locations instead of active ones. */
  archived: boolean;
  /** Narrows to one company; the header company still applies when it is set. */
  companyId?: string;
};

export const DEFAULT_LOCATION_QUERY: LocationQuery = {
  page: 1,
  size: 20,
  search: "",
  code: "",
  tag: "",
  archived: false,
};

/** Lists locations of the host's selected company (the host sends `X-Company-Id`). */
export function listLocations(client: Client, q: LocationQuery, signal?: AbortSignal): Promise<PageLocationOut> {
  return unwrap(
    listLocationsApiPlatformLocationsGet({
      client,
      signal,
      query: {
        page: q.page,
        size: q.size,
        search: q.search || undefined,
        code: q.code || undefined,
        tags: q.tag ? [q.tag] : undefined,
        company_id: q.companyId || undefined,
        status: q.archived ? LOCATION_STATUS.archived : LOCATION_STATUS.active,
      },
    }),
  );
}

export function createLocation(client: Client, body: LocationIn): Promise<LocationOut> {
  return unwrap(createLocationApiPlatformLocationsPost({ client, body }));
}

export function updateLocation(client: Client, id: string, body: LocationIn): Promise<LocationOut> {
  return unwrap(updateLocationApiPlatformLocationsLocationIdPut({ client, path: { location_id: id }, body }));
}

export function archiveLocation(client: Client, id: string): Promise<LocationOut> {
  return unwrap(archiveLocationApiPlatformLocationsLocationIdArchivePost({ client, path: { location_id: id } }));
}

/** Active hierarchy nodes of the tenant, for the location form. */
export function listHierarchyNodes(client: Client, signal?: AbortSignal): Promise<HierarchyNodeOut[]> {
  return unwrap(listHierarchyNodesApiPlatformHierarchyNodesGet({ client, signal }));
}
