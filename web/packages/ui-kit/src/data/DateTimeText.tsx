/** The tenant's date format (009 T17; FR-009-20). */
export type DateFormat = "D MMM YYYY" | "DD/MM/YYYY" | "MM/DD/YYYY" | "YYYY-MM-DD";
let current: DateFormat = "D MMM YYYY";
/**
 * The host sets the signed-in tenant's format once, from the session, before any screen shows;
 * the kit is one shared copy, so every remote's dates follow it.
 */
export const setDateFormat = (format: DateFormat | undefined) => {
  current = format ?? "D MMM YYYY";
};
export const dateFormat = (): DateFormat => current;

/** Day, month and year in the tenant's format; `parts` from Intl with 2-digit day and month. */
function ordered(p: Record<string, string>, format: DateFormat): string {
  if (format === "DD/MM/YYYY") return `${p.day}/${p.month}/${p.year}`;
  if (format === "MM/DD/YYYY") return `${p.month}/${p.day}/${p.year}`;
  return `${p.year}-${p.month}-${p.day}`;
}

function partsOf(date: Date, options: Intl.DateTimeFormatOptions): Record<string, string> {
  return Object.fromEntries(new Intl.DateTimeFormat("en-GB", options).formatToParts(date).map((x) => [x.type, x.value]));
}

/**
 * A calendar date (`YYYY-MM-DD`, or an instant read in `timeZone`) in the tenant's format, for
 * example "6 Jan 2027" or "06/01/2027". Returns the value unchanged when it is not a date.
 */
export function formatDate(value: string | Date, format: DateFormat = current, timeZone = "UTC"): string {
  const date = typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value) ? new Date(`${value}T12:00:00Z`) : toDate(value);
  // A date-shaped value that is no calendar day (2027-13-01) is shown as given (CodeAnt on #417).
  if (!date || Number.isNaN(date.getTime())) return String(value);
  const zone = /^\d{4}-\d{2}-\d{2}$/.test(String(value)) || !validZone(timeZone) ? "UTC" : timeZone;
  if (format === "D MMM YYYY") return new Intl.DateTimeFormat("en-GB", { timeZone: zone, day: "numeric", month: "short", year: "numeric" }).format(date);
  return ordered(partsOf(date, { timeZone: zone, day: "2-digit", month: "2-digit", year: "numeric" }), format);
}

/** Matches an ISO 8601 instant with an explicit zone: `Z` or `+hh:mm` / `-hh:mm`. */
const ISO_INSTANT = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2})$/;

function toDate(value: string | Date): Date | null {
  if (value instanceof Date) return Number.isNaN(value.getTime()) ? null : value;
  // A time with no zone is ambiguous (constitution Article 7): refuse it rather than guess.
  if (!ISO_INSTANT.test(value)) return null;
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? null : d;
}

function validZone(timeZone: string): boolean {
  try {
    new Intl.DateTimeFormat("en-GB", { timeZone });
    return true;
  } catch {
    return false;
  }
}

export type FormattedTime = { text: string; zoneName: string; iso: string; timeZone: string };

/**
 * Format a UTC instant in an IANA time zone, for example 09:00Z in Asia/Kolkata gives
 * "18 Dec 2026, 14:30" and zone name "GMT+5:30". Returns null for an invalid or zoneless value.
 * An unknown time zone falls back to UTC so the time is still exact.
 */
export function formatInZone(value: string | Date, timeZone: string, format: DateFormat = current): FormattedTime | null {
  const date = toDate(value);
  if (!date) return null;
  const zone = validZone(timeZone) ? timeZone : "UTC";
  const options: Intl.DateTimeFormatOptions = { timeZone: zone, hour: "2-digit", minute: "2-digit", hourCycle: "h23", year: "numeric" };
  const text =
    format === "D MMM YYYY"
      ? new Intl.DateTimeFormat("en-GB", { ...options, day: "numeric", month: "short" }).format(date)
      : ((p) => `${ordered(p, format)}, ${p.hour}:${p.minute}`)(partsOf(date, { ...options, day: "2-digit", month: "2-digit" }));
  const zoneName =
    new Intl.DateTimeFormat("en-GB", { timeZone: zone, timeZoneName: "short" })
      .formatToParts(date)
      .find((p) => p.type === "timeZoneName")?.value ?? zone;
  return { text, zoneName, iso: date.toISOString(), timeZone: zone };
}

export type DateTimeTextProps = {
  /** A UTC instant: ISO string with a zone, or a Date. */
  value: string | Date;
  /** IANA time zone of the record's location, for example `Europe/London`. */
  timeZone: string;
  /** Text shown when the value is missing or invalid. */
  fallback?: string;
};

/** Shows a stored UTC time in the location's time zone, with the zone name, in the tenant's
 * date format (009 T17). */
export function DateTimeText({ value, timeZone, fallback = "Invalid date" }: DateTimeTextProps) {
  const formatted = formatInZone(value, timeZone);
  if (!formatted) return <span className="ga-datetime ga-datetime--invalid">{fallback}</span>;
  return (
    <time className="ga-datetime" dateTime={formatted.iso} title={`${formatted.timeZone}, ${formatted.iso}`}>
      {formatted.text} <span className="ga-datetime__zone">{formatted.zoneName}</span>
    </time>
  );
}
