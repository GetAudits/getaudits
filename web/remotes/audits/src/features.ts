/**
 * Feature key and actions this remote uses, as granted by the platform service (005 plan A7).
 * View lists and opens audits; Create starts them; Edit answers and submits; Archive archives,
 * restores and cancels; Others acts on audits of other auditors; Reopen reopens a submitted one.
 * The audits service checks every action again on each call.
 */
export const ACTIONS = {
  view: "audit:portal:view",
  create: "audit:portal:create",
  edit: "audit:portal:edit",
  archive: "audit:portal:archive",
  others: "audit:portal:others",
  reopen: "audit:portal:reopen",
} as const;

export const REQUIRED_FEATURES: Record<string, string[]> = {
  "feat:audits": Object.values(ACTIONS),
};
