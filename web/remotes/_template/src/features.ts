/**
 * The feature keys and actions this remote uses. The stub host grants these; the real host reads
 * them from the user's entitlement, and the server checks them again on every call.
 */
export const REQUIRED_FEATURES: Record<string, string[]> = {
  "feat:template": ["template:portal:view", "template:portal:edit"],
};

export const ACTIONS = {
  view: "template:portal:view",
  edit: "template:portal:edit",
} as const;
