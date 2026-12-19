import type { CalendarItem } from "../api/generated/schedules/types.gen";
import { zoneDateTime } from "../occurrences/actionsApi";

/** Calendar dates are plain YYYY-MM-DD strings; arithmetic runs in UTC so no zone shifts them. */
function parse(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y!, m! - 1, d!));
}

function format(d: Date): string {
  return d.toISOString().slice(0, 10);
}

export function addDays(iso: string, n: number): string {
  const d = parse(iso);
  d.setUTCDate(d.getUTCDate() + n);
  return format(d);
}

/** The same day of the month n months on, clamped to the month's last day. */
export function addMonths(iso: string, n: number): string {
  const d = parse(iso);
  const day = d.getUTCDate();
  const target = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + n, 1));
  const last = new Date(Date.UTC(target.getUTCFullYear(), target.getUTCMonth() + 1, 0)).getUTCDate();
  target.setUTCDate(Math.min(day, last));
  return format(target);
}

/** Monday of the week holding the date (weeks start on Monday, as the schedule rules do). */
export function weekStart(iso: string): string {
  const d = parse(iso);
  return addDays(iso, -((d.getUTCDay() + 6) % 7));
}

/** Six whole weeks covering the date's month: 42 days, within the service's 62-day limit. */
export function monthGrid(iso: string): string[] {
  const first = iso.slice(0, 8) + "01";
  const start = weekStart(first);
  return Array.from({ length: 42 }, (_, i) => addDays(start, i));
}

export function weekGrid(iso: string): string[] {
  const start = weekStart(iso);
  return Array.from({ length: 7 }, (_, i) => addDays(start, i));
}

export function sameMonth(a: string, b: string): boolean {
  return a.slice(0, 7) === b.slice(0, 7);
}

/** "Monday 11 January 2027". */
export function longDate(iso: string): string {
  return new Intl.DateTimeFormat("en-GB", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  }).format(parse(iso));
}

/** "January 2027". */
export function monthTitle(iso: string): string {
  return new Intl.DateTimeFormat("en-GB", { month: "long", year: "numeric", timeZone: "UTC" }).format(parse(iso));
}

/** Items by the local date they start on, in their location's time zone (FR-004-06), by time. */
export function byLocalDate(items: CalendarItem[]): Map<string, { item: CalendarItem; time: string }[]> {
  const out = new Map<string, { item: CalendarItem; time: string }[]>();
  for (const item of items) {
    const { date, time } = zoneDateTime(item.startsAt, item.timeZone);
    const list = out.get(date) ?? [];
    list.push({ item, time });
    out.set(date, list);
  }
  for (const list of out.values()) list.sort((a, b) => a.time.localeCompare(b.time) || a.item.title.localeCompare(b.item.title));
  return out;
}
