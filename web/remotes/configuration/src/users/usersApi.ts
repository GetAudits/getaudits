import { unwrap } from "../api/errors";
import type { Client } from "../api/generated/client";
import {
  accessPreviewApiPlatformAccessPreviewPost,
  archiveUserApiPlatformUsersUserIdArchivePost,
  inviteUserApiPlatformUsersInvitePost,
  licenceSeatsApiPlatformLicenceSeatsGet,
  peopleTreeApiPlatformUsersPeopleTreeGet,
  listRolesApiPlatformRolesGet,
  listUsersApiPlatformUsersGet,
  resendInviteApiPlatformUsersUserIdResendInvitePost,
  resetApiPlatformUsersUserIdSecondStepResetPost,
  restoreUserApiPlatformUsersUserIdRestorePost,
  updateUserApiPlatformUsersUserIdPut,
  userActivityApiPlatformUsersUserIdActivityGet,
} from "../api/generated/sdk.gen";
import type {
  ActivityOut,
  LicenceSeatsOut,
  PageActivityOut,
  PageUserOut,
  PersonNode,
  PreviewOut,
  RoleOut,
  UserInvite,
  UserOut,
  UserUpdate,
} from "../api/generated/types.gen";

export type { ActivityOut, LicenceSeatsOut, PersonNode, PreviewOut, RoleOut, UserInvite, UserOut, UserUpdate };

export type Tier = "FULL" | "LITE" | "GUEST";
export const TIERS: Tier[] = ["FULL", "LITE", "GUEST"];
export const TIER_LABEL: Record<string, string> = { FULL: "Full", LITE: "Lite", GUEST: "Guest" };
export const STATUS_LABEL: Record<string, string> = {
  active: "Active",
  invited: "Invited",
  expired: "Expired",
  archived: "Archived",
};
/** Page sizes for every list in feature 002 (FR-002-01). */
export const PAGE_SIZES = [10, 15, 25, 50, 100];

export type UserQuery = {
  page: number;
  size: number;
  search: string;
  licence: "" | Tier;
  /** Role id: people who hold that role. */
  role: string;
  /** "" means every status except archived. */
  status: "" | "active" | "invited" | "expired" | "archived";
  access: "" | "none" | "defined";
  sort: string;
};

export const DEFAULT_USER_QUERY: UserQuery = {
  page: 1,
  size: 25,
  search: "",
  licence: "",
  role: "",
  status: "",
  access: "",
  sort: "name",
};

export function listUsers(client: Client, q: UserQuery, signal?: AbortSignal): Promise<PageUserOut> {
  return unwrap(
    listUsersApiPlatformUsersGet({
      client,
      signal,
      query: {
        page: q.page,
        size: q.size,
        search: q.search || undefined,
        licence: q.licence || undefined,
        roleId: q.role || undefined,
        status: q.status || undefined,
        access: q.access || undefined,
        sort: q.sort,
      },
    }),
  );
}

/** Active and invited people, for the reports-to picker and the people tree (Q7). */
export async function people(client: Client, signal?: AbortSignal): Promise<PersonNode[]> {
  return (await unwrap(peopleTreeApiPlatformUsersPeopleTreeGet({ client, signal }))).items;
}

export function licenceSeats(client: Client, signal?: AbortSignal): Promise<LicenceSeatsOut> {
  return unwrap(licenceSeatsApiPlatformLicenceSeatsGet({ client, signal }));
}

/** Every active role, page by page: the service sends at most 100 at a time. */
export async function activeRoles(client: Client, signal?: AbortSignal, licence?: Tier): Promise<RoleOut[]> {
  const out: RoleOut[] = [];
  for (let page = 1; ; page++) {
    const got = await unwrap(
      listRolesApiPlatformRolesGet({ client, signal, query: { licence, page, size: 100, status: 1 } }),
    );
    out.push(...got.items);
    if (page >= got.totalPages) return out;
  }
}

/** Active roles for one licence tier (AC-002-02: the role list follows the licence). */
export async function rolesFor(client: Client, licence: Tier, signal?: AbortSignal): Promise<RoleOut[]> {
  return (await activeRoles(client, signal, licence)).filter((r) => r.licenceType === licence && r.name !== "Owner");
}

export function previewPolicies(client: Client, policyIds: string[], signal?: AbortSignal): Promise<PreviewOut> {
  return unwrap(accessPreviewApiPlatformAccessPreviewPost({ client, signal, body: { policyIds } }));
}

export function inviteUser(client: Client, body: UserInvite): Promise<UserOut> {
  return unwrap(inviteUserApiPlatformUsersInvitePost({ client, body }));
}

export function updateUser(client: Client, id: string, body: UserUpdate): Promise<UserOut> {
  return unwrap(updateUserApiPlatformUsersUserIdPut({ client, path: { user_id: id }, body }));
}

export function archiveUser(client: Client, id: string): Promise<UserOut> {
  return unwrap(archiveUserApiPlatformUsersUserIdArchivePost({ client, path: { user_id: id } }));
}

/** 031 (FR-031-13): for a lost phone; it signs the person out everywhere and emails them. */
export function resetSecondStep(client: Client, id: string): Promise<unknown> {
  return unwrap(resetApiPlatformUsersUserIdSecondStepResetPost({ client, path: { user_id: id } }));
}

export function restoreUser(client: Client, id: string): Promise<UserOut> {
  return unwrap(restoreUserApiPlatformUsersUserIdRestorePost({ client, path: { user_id: id } }));
}

export function resendInvite(client: Client, id: string): Promise<UserOut> {
  return unwrap(resendInviteApiPlatformUsersUserIdResendInvitePost({ client, path: { user_id: id } }));
}

export function userActivity(client: Client, id: string, signal?: AbortSignal): Promise<PageActivityOut> {
  return unwrap(
    userActivityApiPlatformUsersUserIdActivityGet({ client, signal, path: { user_id: id }, query: { size: 50 } }),
  );
}
