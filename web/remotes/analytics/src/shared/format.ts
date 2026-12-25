import { formatDate } from "@getaudits/ui-kit";
/** Figures as people read them; a missing value says so instead of showing 0. */
export const NO_DATA = "No data";

/** A percentage with one decimal at most; the CSV exports keep the full figure. */
export const pct = (v: number | null | undefined) => (v === null || v === undefined ? NO_DATA : `${Number(v.toFixed(1))}%`);
export const num = (v: number | null | undefined) => (v === null || v === undefined ? NO_DATA : String(v));

/** Minutes as "1 h 5 min" or "45 min". */
export function duration(minutes: number | null | undefined): string {
  if (minutes === null || minutes === undefined) return NO_DATA;
  const total = Math.round(minutes);
  const h = Math.floor(total / 60);
  const m = total % 60;
  return h ? `${h} h ${m} min` : `${m} min`;
}

/** A YYYY-MM-DD date in the tenant's format (009 T17), "6 Jan 2027" by default; dates are
 * calendar days, so no time zone applies. */
export function day(iso: string): string {
  return formatDate(iso);
}

/** A period start as "Jan 2027" (month) or "w/c 4 Jan 2027" (week). */
export function periodLabel(iso: string, interval: "month" | "week"): string {
  const d = new Date(`${iso}T00:00:00Z`);
  if (Number.isNaN(d.getTime())) return iso;
  return interval === "month"
    ? d.toLocaleDateString("en-GB", { month: "short", year: "numeric", timeZone: "UTC" })
    : `w/c ${day(iso)}`;
}
