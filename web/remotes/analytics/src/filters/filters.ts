/**
 * The filter bar's state, kept in the page address (FR-007-01, 02): `from`, `to`, `company`,
 * `checklist`, `location`, `locationTag`, `personSeen` (009 FR-009-26), `field`
 * (`<field id>:<value>`) and `failedOnly`, the
 * names the analytics service reads. An absent date means the default period (the last 30 days,
 * counted by the service from its own today).
 */
export const DEFAULT_DAYS = 30;
export const MAX_DAYS = 366;
export const LIST_KEYS = ["company", "checklist", "location", "locationTag", "personSeen", "field"] as const;
export type ListKey = (typeof LIST_KEYS)[number];
const KEYS = ["from", "to", "failedOnly", ...LIST_KEYS] as const;

export type Filters = {
  from: string;
  to: string;
  failedOnly: boolean;
} & Record<ListKey, string[]>;

/** Today's date in the browser, YYYY-MM-DD. */
export function isoToday(now: Date = new Date()): string {
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60000);
  return local.toISOString().slice(0, 10);
}

export function addDays(day: string, days: number): string {
  const d = new Date(`${day}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

export function defaultFilters(today: string): Filters {
  return {
    from: addDays(today, -(DEFAULT_DAYS - 1)),
    to: today,
    failedOnly: false,
    company: [],
    checklist: [],
    location: [],
    locationTag: [],
    personSeen: [],
    field: [],
  };
}

const unique = (values: string[]) => [...new Set(values.filter(Boolean))];

export function readFilters(params: URLSearchParams, today: string): Filters {
  const base = defaultFilters(today);
  const to = params.get("to") || base.to;
  const from = params.get("from") || (params.get("to") ? addDays(to, -(DEFAULT_DAYS - 1)) : base.from);
  const lists = Object.fromEntries(LIST_KEYS.map((k) => [k, unique(params.getAll(k))])) as Record<ListKey, string[]>;
  return { ...lists, from, to, failedOnly: params.get("failedOnly") === "true" };
}

/**
 * The page address for `filters`: other parameters are kept; the dates are left out when they
 * are the default period, so a bookmark without dates always means "the last 30 days".
 */
export function writeFilters(params: URLSearchParams, filters: Filters, today: string): URLSearchParams {
  const next = new URLSearchParams(params);
  for (const key of KEYS) next.delete(key);
  const base = defaultFilters(today);
  if (filters.from !== base.from || filters.to !== base.to) {
    next.set("from", filters.from);
    next.set("to", filters.to);
  }
  for (const key of LIST_KEYS) for (const value of unique(filters[key])) next.append(key, value);
  if (filters.failedOnly) next.set("failedOnly", "true");
  next.delete("page"); // new filters start at the first page of results
  return next;
}

/** The query string the analytics service gets: the filter parameters of the address only. */
export function apiQuery(params: URLSearchParams, extra: Record<string, string | undefined> = {}): string {
  const out = new URLSearchParams();
  for (const key of KEYS) for (const value of params.getAll(key)) out.append(key, value);
  for (const [key, value] of Object.entries(extra)) if (value !== undefined && value !== "") out.set(key, value);
  const text = out.toString();
  return text ? `?${text}` : "";
}

/** How many filters differ from the defaults, for "Clear filters (n)"; empty values do not count. */
export function activeCount(params: URLSearchParams, today: string): number {
  const filters = readFilters(params, today);
  const base = defaultFilters(today);
  let n = filters.from !== base.from || filters.to !== base.to ? 1 : 0;
  for (const key of LIST_KEYS) if (filters[key].length) n += 1;
  if (filters.failedOnly) n += 1;
  return n;
}

/** A real calendar date written YYYY-MM-DD (so 2027-02-30 and 9999-99-99 are refused). */
export function isIsoDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const d = new Date(`${value}T00:00:00Z`);
  return !Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === value;
}
