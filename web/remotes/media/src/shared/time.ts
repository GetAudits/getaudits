import { formatInZone } from "@getaudits/ui-kit";

/** The viewer's own zone, for times that belong to no location (media reports). */
export const VIEWER_ZONE = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";

/** A time in the location's zone, with the zone named (constitution Article 7). */
export function inZone(value: string, zone: string | null | undefined): string {
  const tz = zone || "UTC";
  return `${formatInZone(value, tz)?.text ?? value} (${tz})`;
}

export function fileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}
