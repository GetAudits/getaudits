/**
 * Feature keys and actions this remote uses, as granted by the platform service (009 T1): Full
 * users set up workflows (`feat:workflows`); approvers, Full or Lite, see and decide approvals
 * (`feat:approvals`). The workflows service checks every action again.
 */
export const WORKFLOWS = {
  view: "workflow:portal:view",
  create: "workflow:portal:create",
  edit: "workflow:portal:edit",
  archive: "workflow:portal:archive",
} as const;

export const APPROVALS = {
  view: "approval:portal:view",
  decide: "approval:portal:edit",
} as const;

export const REQUIRED_FEATURES: Record<string, string[]> = {
  "feat:workflows": Object.values(WORKFLOWS),
  "feat:approvals": Object.values(APPROVALS),
};
