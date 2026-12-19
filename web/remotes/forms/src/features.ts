/**
 * Feature key and actions this remote uses, as granted by the platform service (003 plan A9:
 * Read only views; Edit creates, edits and publishes; Full also archives, restores and
 * unpublishes). The forms service checks them again on every call (FR-003-42).
 */
export const REQUIRED_FEATURES: Record<string, string[]> = {
  "feat:checklists": [
    "checklist:portal:view",
    "checklist:portal:create",
    "checklist:portal:edit",
    "checklist:portal:archive",
  ],
};

export const ACTIONS = {
  view: "checklist:portal:view",
  create: "checklist:portal:create",
  edit: "checklist:portal:edit",
  archive: "checklist:portal:archive",
} as const;
