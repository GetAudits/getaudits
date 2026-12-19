/**
 * Feature key and actions this remote uses, as granted by the platform service (004 plan A5).
 * View lists occurrences; Edit and Full create and change schedules; the extra capabilities
 * (skip, lock, reassign, others) are granted one by one. The schedules service checks every
 * action again on each call.
 */
export const ACTIONS = {
  view: "schedule:portal:view",
  create: "schedule:portal:create",
  edit: "schedule:portal:edit",
  archive: "schedule:portal:archive",
  skip: "schedule:portal:skip",
  lock: "schedule:portal:lock",
  reassign: "schedule:portal:reassign",
  others: "schedule:portal:others",
} as const;

export const REQUIRED_FEATURES: Record<string, string[]> = {
  "feat:schedules": Object.values(ACTIONS),
};
