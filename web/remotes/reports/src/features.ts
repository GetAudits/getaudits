/**
 * Feature keys and actions this remote uses, as granted by the platform service (006 plan A22).
 * View opens reports and summaries; Edit changes report settings and adds logos; Archive removes a
 * checklist's own settings and archives logos. The reports service checks every action again.
 */
export const REPORTS = {
  view: "report:portal:view",
  create: "report:portal:create",
  edit: "report:portal:edit",
  archive: "report:portal:archive",
} as const;

export const REQUIRED_FEATURES: Record<string, string[]> = {
  "feat:reports": Object.values(REPORTS),
};
