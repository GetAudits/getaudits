/**
 * Wall times in a location's time zone (constitution: UTC stored, shown in the location's zone).
 * A due date is picked as the location's local date and time and sent as a UTC instant.
 */

function parts(instant: number, timeZone: string): Record<string, number> {
  const out: Record<string, number> = {};
  const format = new Intl.DateTimeFormat("en-GB", {
    timeZone,
    hourCycle: "h23",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
  for (const p of format.formatToParts(new Date(instant))) {
    if (p.type !== "literal") out[p.type] = Number(p.value);
  }
  return out;
}

/** Milliseconds the zone is ahead of UTC at that instant. */
function offset(instant: number, timeZone: string): number {
  const p = parts(instant, timeZone);
  const asUtc = Date.UTC(p.year!, p.month! - 1, p.day!, p.hour!, p.minute!, p.second!);
  return asUtc - Math.floor(instant / 1000) * 1000;
}

/** `YYYY-MM-DDTHH:MM` of an instant in a zone, for a `datetime-local` input. */
export function toZoneInput(iso: string | Date, timeZone: string): string {
  const p = parts(new Date(iso).getTime(), timeZone);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${p.year}-${pad(p.month!)}-${pad(p.day!)}T${pad(p.hour!)}:${pad(p.minute!)}`;
}

/**
 * The UTC instant of a `YYYY-MM-DDTHH:MM` wall time in a zone, or null when the text is not a
 * time. A time skipped by a clock change moves forward with the clock.
 */
export function fromZoneInput(value: string, timeZone: string): string | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})$/.exec(value);
  if (!m) return null;
  const wall = Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]), Number(m[4]), Number(m[5]));
  let guess = wall - offset(wall, timeZone);
  // A second pass settles times next to a clock change.
  guess = wall - offset(guess, timeZone);
  return new Date(guess).toISOString();
}
