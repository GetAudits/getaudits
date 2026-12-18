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
export function formatInZone(value: string | Date, timeZone: string): FormattedTime | null {
  const date = toDate(value);
  if (!date) return null;
  const zone = validZone(timeZone) ? timeZone : "UTC";
  const text = new Intl.DateTimeFormat("en-GB", {
    timeZone: zone,
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).format(date);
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

/** Shows a stored UTC time in the location's time zone, with the zone name. */
export function DateTimeText({ value, timeZone, fallback = "Invalid date" }: DateTimeTextProps) {
  const formatted = formatInZone(value, timeZone);
  if (!formatted) return <span className="ga-datetime ga-datetime--invalid">{fallback}</span>;
  return (
    <time className="ga-datetime" dateTime={formatted.iso} title={`${formatted.timeZone}, ${formatted.iso}`}>
      {formatted.text} <span className="ga-datetime__zone">{formatted.zoneName}</span>
    </time>
  );
}
