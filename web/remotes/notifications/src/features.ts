/**
 * Feature keys and actions this remote uses, as granted by the platform service (006 plan A22).
 * Everyone may read their own notifications and preferences without any of these. Notification
 * settings (system and custom notifications, templates, channels, the delivery log and
 * broadcasts) sit under `feat:notifications_admin`; distribution rules under `feat:distribution`.
 * The notifications service checks every action again.
 */
export const SETTINGS = {
  view: "notification_setting:portal:view",
  create: "notification_setting:portal:create",
  edit: "notification_setting:portal:edit",
  archive: "notification_setting:portal:archive",
} as const;

export const RULES = {
  view: "distribution:portal:view",
  create: "distribution:portal:create",
  edit: "distribution:portal:edit",
  archive: "distribution:portal:archive",
} as const;

export const REQUIRED_FEATURES: Record<string, string[]> = {
  "feat:notifications_admin": Object.values(SETTINGS),
  "feat:distribution": Object.values(RULES),
};

/** The four actions of one area, for the shared list and editor screens. */
export type Actions = { view: string; create: string; edit: string; archive: string };
