/**
 * IANA time zones for the location form. The platform service checks the name again with
 * Python's zoneinfo (services/shared/src/getaudits_shared/timeutil.py).
 */

/**
 * Current names that some browsers list only under an older name (ICU keeps the old one as
 * canonical). Each pair is [current, older]; the list shows the current name only.
 */
const RENAMED: [string, string][] = [
  ["Asia/Kolkata", "Asia/Calcutta"],
  ["Asia/Kathmandu", "Asia/Katmandu"],
  ["Asia/Ho_Chi_Minh", "Asia/Saigon"],
  ["Asia/Yangon", "Asia/Rangoon"],
  ["Europe/Kyiv", "Europe/Kiev"],
  ["America/Nuuk", "America/Godthab"],
  ["Atlantic/Faroe", "Atlantic/Faeroe"],
  ["Pacific/Kanton", "Pacific/Enderbury"],
];

/** True when the zone is one this browser offers, exact name (zoneinfo names are case sensitive). */
export function isValidTimeZone(name: string): boolean {
  return allTimeZones().includes(name);
}

let cache: string[] | null = null;

/** Every zone name to offer, sorted, with UTC first. */
export function allTimeZones(): string[] {
  if (cache) return cache;
  const listed = typeof Intl.supportedValuesOf === "function" ? Intl.supportedValuesOf("timeZone") : [];
  const names = new Set(listed);
  for (const [current, older] of RENAMED) {
    names.delete(older);
    names.add(current);
  }
  names.delete("UTC");
  cache = ["UTC", ...[...names].sort()];
  return cache;
}

/** Options for a select; keeps `current` listed even if this browser does not offer it. */
export function timeZoneOptions(current?: string): string[] {
  const all = allTimeZones();
  return current && !all.includes(current) ? [current, ...all] : all;
}

/** The browser's own zone when it is offered, else UTC; the default for a new location. */
export function defaultTimeZone(): string {
  const own = Intl.DateTimeFormat().resolvedOptions().timeZone;
  const renamed = RENAMED.find(([, older]) => older === own)?.[0] ?? own;
  return allTimeZones().includes(renamed) ? renamed : "UTC";
}
