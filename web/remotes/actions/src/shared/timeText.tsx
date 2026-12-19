import { formatInZone } from "@getaudits/ui-kit";
import type { ReactNode } from "react";

/** A UTC time shown in the location's zone, with the zone's name; "None" when missing. */
export function timeText(iso: string | null | undefined, zone: string): ReactNode {
  if (!iso) return "None";
  const t = formatInZone(iso, zone);
  return t ? <time dateTime={t.iso}>{`${t.text} ${t.zoneName}`}</time> : iso;
}
