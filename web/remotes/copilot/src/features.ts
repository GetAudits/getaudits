/**
 * Feature keys and actions this remote uses, as granted by the platform service (010 T1, T9):
 * anyone with Copilot access asks it (`feat:copilot`, left out of `/me` while AI is off);
 * configuration Full users manage the AI switch (`feat:ai_settings`). The copilot service checks
 * every request again.
 */
export const COPILOT = { view: "copilot:portal:view" } as const;

export const AI_SETTINGS = {
  view: "ai_setting:portal:view",
  edit: "ai_setting:portal:edit",
} as const;

export const REQUIRED_FEATURES: Record<string, string[]> = {
  "feat:copilot": Object.values(COPILOT),
  "feat:ai_settings": Object.values(AI_SETTINGS),
};
