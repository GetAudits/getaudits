/**
 * What this remote uses. Help is for everyone who is signed in. The staff pages need `feat:staff`,
 * which the platform gives only to people of GetAudits' own organisation (027 FR-027-05), by role.
 * The platform service checks every request again.
 */
export const STAFF = {
  view: "staff:portal:view",
  help: "staff:help:edit",
  announce: "staff:announcement:edit",
  plans: "staff:plan:edit",
  team: "staff:team:edit",
} as const;

export const STAFF_FEATURES: Record<string, string[]> = { "feat:staff": Object.values(STAFF) };
