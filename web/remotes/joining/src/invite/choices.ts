import type { Client } from "../api/generated/platform/client";
import { unwrap } from "../api/errors";
import { licenceSeatsApiPlatformLicenceSeatsGet, listLocationsApiPlatformLocationsGet, listRolesApiPlatformRolesGet } from "../api/generated/platform/sdk.gen";
import type { RoleOut } from "../api/generated/platform/types.gen";

export type Tier = "FULL" | "LITE" | "GUEST";
export const TIERS: Record<Tier, string> = { FULL: "Full", LITE: "Lite", GUEST: "Guest" };
export type Role = RoleOut & { licenceType: Tier };

/** Every active role, all pages of it. A role belongs to one licence, so choosing it chooses both. */
export async function allRoles(client: Client, signal: AbortSignal): Promise<Role[]> {
  const roles: RoleOut[] = [];
  for (let page = 1; ; page++) {
    const answer = await unwrap(listRolesApiPlatformRolesGet({ client, query: { page, size: 100, status: 1 }, signal }));
    roles.push(...answer.items);
    if (page >= answer.totalPages) break;
  }
  // Nobody is invited as Owner of an organisation that has one.
  return roles.filter((r): r is Role => r.licenceType in TIERS && !(r.isSystem && r.name === "Owner")).sort((a, b) => a.name.localeCompare(b.name));
}

/** Free licences of each kind; null where there is no limit. */
export async function freeSeats(client: Client, signal: AbortSignal): Promise<Record<string, number | null>> {
  const { tiers } = await unwrap(licenceSeatsApiPlatformLicenceSeatsGet({ client, signal }));
  return Object.fromEntries(tiers.map((t) => [t.licenceType, t.available]));
}

export type Place = { id: string; name: string };
export async function findPlaces(client: Client, name: string, signal: AbortSignal): Promise<{ items: Place[]; total: number }> {
  const page = await unwrap(listLocationsApiPlatformLocationsGet({ client, query: { name: name || undefined, page: 1, size: 20, status: 1 }, signal }));
  return { items: page.items.map(({ id, name: n }) => ({ id, name: n })), total: page.total };
}
