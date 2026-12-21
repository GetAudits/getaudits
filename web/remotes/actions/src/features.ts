/**
 * Feature keys and actions this remote uses, as granted by the platform service (006 plan A5).
 * View lists and opens actions; Create raises them; Edit works on them; Archive archives and
 * restores; Others acts on actions of other people; Review closes or rejects submitted ones;
 * Reopen reopens closed ones; Approve extension decides due date requests. Action settings and
 * assignee rules have their own feature. The actions service checks every action again.
 */
export const ACTIONS = {
  view: "action:portal:view",
  create: "action:portal:create",
  edit: "action:portal:edit",
  archive: "action:portal:archive",
  others: "action:portal:others",
  review: "action:portal:review",
  reopen: "action:portal:reopen",
  approveExtension: "action:portal:approve_extension",
} as const;

export const SETTINGS = {
  view: "action_setting:portal:view",
  create: "action_setting:portal:create",
  edit: "action_setting:portal:edit",
  archive: "action_setting:portal:archive",
} as const;

/** Action schedules (009 T24; FR-009-29): Lite licences may view them. */
export const SCHEDULES = {
  view: "action_schedule:portal:view",
  create: "action_schedule:portal:create",
  edit: "action_schedule:portal:edit",
  archive: "action_schedule:portal:archive",
} as const;

export const REQUIRED_FEATURES: Record<string, string[]> = {
  "feat:actions": Object.values(ACTIONS),
  "feat:action_settings": Object.values(SETTINGS),
  "feat:action_schedules": Object.values(SCHEDULES),
};
