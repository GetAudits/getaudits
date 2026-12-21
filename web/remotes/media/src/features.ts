/**
 * Feature keys and actions this remote uses, as granted by the platform service (009 T8): every
 * holder of `feat:media` browses the gallery; Full users also make media reports (create). The
 * media service checks every action again.
 */
export const MEDIA = {
  view: "media:portal:view",
  create: "media:portal:create",
} as const;

export const REQUIRED_FEATURES: Record<string, string[]> = {
  "feat:media": Object.values(MEDIA),
};
