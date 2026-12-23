/**
 * Feature keys and actions this remote uses, as granted by the platform service (007 plan A9):
 * everyone with Analytics can view; Full licences also get export and the full level (which the
 * platform grants as the archive verb) for settings. The analytics service checks every action
 * again.
 */
export const ANALYTICS = {
  view: "analytics:portal:view",
  export: "analytics:portal:export",
  full: "analytics:portal:archive",
} as const;

/** 015 T3: the Brief offers "Start an audit" only to users who may create audits. */
export const AUDITS_CREATE = "audit:portal:create";

export const REQUIRED_FEATURES: Record<string, string[]> = {
  "feat:analytics": Object.values(ANALYTICS),
};
