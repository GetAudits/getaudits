/**
 * What this remote uses (033). Invitations of a company need the same rights as adding a person;
 * those GetAudits sends need `feat:staff`, by role. The joining service checks every request again.
 */
export const INVITE = "user:portal:create";
export const SETTINGS = "user:portal:edit";
export const STAFF = {
  view: "staff:portal:view",
  plans: "staff:plan:edit",
  team: "staff:team:edit",
} as const;

export const USER_FEATURES: Record<string, string[]> = { "feat:users": [INVITE, SETTINGS] };
export const STAFF_FEATURES: Record<string, string[]> = { "feat:staff": Object.values(STAFF) };
export const ALL_FEATURES: Record<string, string[]> = { ...USER_FEATURES, ...STAFF_FEATURES };
