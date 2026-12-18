/**
 * Feature keys and actions this remote uses, as granted by the platform service
 * (services/platform/src/getaudits_platform/entitlements.py). The server checks them again.
 */
export const REQUIRED_FEATURES: Record<string, string[]> = {
  "feat:companies": ["company:portal:view", "company:portal:create", "company:portal:edit", "company:portal:archive"],
  "feat:locations": [
    "location:portal:view",
    "location:portal:create",
    "location:portal:edit",
    "location:portal:archive",
  ],
};

export const ACTIONS = {
  company: {
    view: "company:portal:view",
    create: "company:portal:create",
    edit: "company:portal:edit",
    archive: "company:portal:archive",
  },
  location: {
    view: "location:portal:view",
    create: "location:portal:create",
    edit: "location:portal:edit",
    archive: "location:portal:archive",
  },
} as const;
