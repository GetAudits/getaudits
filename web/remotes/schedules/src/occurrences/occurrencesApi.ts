import { formatDate } from "@getaudits/ui-kit";
import type { SchedulesClient } from "../api/client";
import { unwrap } from "../api/errors";
import type {
  CalendarOut,
  FilterOptionsOut,
  ListOccurrencesApiSchedulesOccurrencesGetData,
  OccurrenceOut,
  OccurrencePage,
  SummaryOut,
} from "../api/generated/schedules/types.gen";
import {
  calendarApiSchedulesOccurrencesCalendarGet,
  filterOptionsApiSchedulesOccurrencesFiltersGet,
  listOccurrencesApiSchedulesOccurrencesGet,
  summaryApiSchedulesOccurrencesSummaryGet,
} from "../api/generated/schedules/sdk.gen";

export type { FilterOptionsOut, OccurrenceOut, OccurrencePage };
export type Status = OccurrenceOut["status"];
type ServerQuery = NonNullable<ListOccurrencesApiSchedulesOccurrencesGetData["query"]>;
export type SortKey = NonNullable<ServerQuery["sort"]>;

/** Tab order and labels (FR-004-21). */
export const STATUSES: { key: Status; label: string }[] = [
  { key: "in_progress", label: "In progress" },
  { key: "to_do", label: "To do" },
  { key: "due_soon", label: "Due soon" },
  { key: "missed", label: "Missed" },
  { key: "completed", label: "Completed" },
  { key: "skipped", label: "Skipped" },
];
export const STATUS_LABEL = Object.fromEntries(STATUSES.map((s) => [s.key, s.label])) as Record<Status, string>;

export const FREQUENCY_LABEL: Record<string, string> = {
  once: "Once",
  daily: "Daily",
  weekly: "Weekly",
  monthly: "Monthly",
  yearly: "Yearly",
};

/** "Weekly", "Every 2 weeks" (BR-004-06 wording). */
export function frequencyText(kind: string, interval: number): string {
  if (interval <= 1 || kind === "once") return FREQUENCY_LABEL[kind] ?? kind;
  const unit = { daily: "days", weekly: "weeks", monthly: "months", yearly: "years" }[kind] ?? kind;
  return `Every ${interval} ${unit}`;
}

/** Everything the list screen can filter on (FR-004-20); empty strings mean "any". */
export type OccurrenceQuery = {
  page: number;
  size: number;
  sort: SortKey;
  direction: "asc" | "desc";
  from: string;
  to: string;
  search: string;
  title: string;
  companyId: string;
  locationId: string;
  departmentId: string;
  category: string;
  frequency: string;
  checklistId: string;
  assigneeId: string;
  startedBy: string;
  started: "" | "yes" | "no";
  createdBy: string;
  reason: string;
  startFrom: string;
  startTo: string;
  status: Status | "";
};

const FILTER_KEYS = [
  "search",
  "title",
  "companyId",
  "locationId",
  "departmentId",
  "category",
  "frequency",
  "checklistId",
  "assigneeId",
  "startedBy",
  "started",
  "createdBy",
  "reason",
  "startFrom",
  "startTo",
] as const;

/** Today and the next 14 days, as local dates in the browser (the server default, FR-004-20). */
export function defaultRange(today: Date = new Date()): { from: string; to: string } {
  const iso = (d: Date) =>
    `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const end = new Date(today);
  end.setDate(end.getDate() + 14);
  return { from: iso(today), to: iso(end) };
}

export function initialQuery(today?: Date): OccurrenceQuery {
  return {
    page: 1,
    size: 25,
    sort: "date",
    direction: "asc",
    ...defaultRange(today),
    search: "",
    title: "",
    companyId: "",
    locationId: "",
    departmentId: "",
    category: "",
    frequency: "",
    checklistId: "",
    assigneeId: "",
    startedBy: "",
    started: "",
    createdBy: "",
    reason: "",
    startFrom: "",
    startTo: "",
    status: "",
  };
}

/** How many filters are set, for "Clear filters (n)"; the date range and status tab are not counted. */
export function activeFilters(q: OccurrenceQuery): number {
  return FILTER_KEYS.filter((k) => q[k] !== "").length;
}

function toServer(q: OccurrenceQuery): ServerQuery {
  const out: ServerQuery = { page: q.page, size: q.size, sort: q.sort, direction: q.direction, from: q.from, to: q.to };
  for (const key of FILTER_KEYS) {
    const value = q[key];
    if (value !== "") (out as Record<string, unknown>)[key] = value;
  }
  if (q.status) out.status = [q.status];
  return out;
}

/** The filters alone, for the calendar and summary, which take their own dates (FR-004-22, 23). */
function filterParams(q: OccurrenceQuery): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const key of FILTER_KEYS) if (q[key] !== "") out[key] = q[key];
  if (q.status) out.status = [q.status];
  return out;
}

export function loadCalendar(
  client: SchedulesClient,
  q: OccurrenceQuery,
  range: { from: string; to: string },
  signal: AbortSignal,
): Promise<CalendarOut> {
  return unwrap(calendarApiSchedulesOccurrencesCalendarGet({ client, signal, query: { ...filterParams(q), ...range } }));
}

export type GroupBy = SummaryOut["groupBy"];

/** Counts by status per group for the list's dates and filters; the status tab does not apply. */
export function loadSummary(client: SchedulesClient, q: OccurrenceQuery, groupBy: GroupBy, signal: AbortSignal): Promise<SummaryOut> {
  const rest = filterParams(q);
  delete rest.status;
  return unwrap(
    summaryApiSchedulesOccurrencesSummaryGet({ client, signal, query: { ...rest, from: q.from, to: q.to, groupBy } }),
  );
}

export function listOccurrences(client: SchedulesClient, q: OccurrenceQuery, signal: AbortSignal): Promise<OccurrencePage> {
  return unwrap(listOccurrencesApiSchedulesOccurrencesGet({ client, signal, query: toServer(q) }));
}

export function loadFilterOptions(client: SchedulesClient, signal: AbortSignal): Promise<FilterOptionsOut> {
  return unwrap(filterOptionsApiSchedulesOccurrencesFiltersGet({ client, signal }));
}

/** The local date and time of an instant at a location, for the Date and Timeframe columns. */
export function localParts(iso: string, timeZone: string): { date: string; time: string } {
  const at = new Date(iso);
  const zone = (() => {
    try {
      new Intl.DateTimeFormat("en-GB", { timeZone });
      return timeZone;
    } catch {
      return "UTC";
    }
  })();
  // The weekday, then the date in the tenant's format (009 T17; FR-009-20).
  const weekday = new Intl.DateTimeFormat("en-GB", { timeZone: zone, weekday: "short" }).format(at);
  const date = `${weekday} ${formatDate(at, undefined, zone)}`;
  const time = new Intl.DateTimeFormat("en-GB", { timeZone: zone, hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).format(at);
  return { date, time };
}

/** One schedule's own dates, for its page. */
export function scheduleDates(
  client: SchedulesClient,
  scheduleId: string,
  query: { page: number; size: number; from: string; to: string },
  signal: AbortSignal,
): Promise<OccurrencePage> {
  return unwrap(listOccurrencesApiSchedulesOccurrencesGet({ client, signal, query: { ...query, scheduleId, sort: "date", direction: "asc" } }));
}
