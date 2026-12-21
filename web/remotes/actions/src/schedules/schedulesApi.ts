import type { ActionsClient, PlatformClient } from "../api/client";
import { unwrap } from "../api/errors";
import {
  archiveScheduleApiActionsActionSchedulesScheduleIdArchivePost,
  createScheduleApiActionsActionSchedulesPost,
  listSchedulesApiActionsActionSchedulesGet,
  restoreScheduleApiActionsActionSchedulesScheduleIdRestorePost,
  scheduleCalendarApiActionsActionSchedulesCalendarGet,
  scheduleConfigurationsApiActionsActionSchedulesConfigurationsGet,
  summaryApiActionsActionSchedulesSummaryGet,
  updateScheduleApiActionsActionSchedulesScheduleIdPut,
} from "../api/generated/schedules/sdk.gen";
import type {
  ActionScheduleIn,
  ActionScheduleOut,
  PageActionScheduleOut,
  ScheduleCalendarOut,
  ScheduleConfigurationOut,
  ScheduleSummaryOut,
} from "../api/generated/schedules/types.gen";
import { actionSchedulePicksApiPlatformActionSchedulePicksGet } from "../api/generated/platform/sdk.gen";

export type { ActionScheduleIn, ActionScheduleOut, ScheduleCalendarOut, ScheduleConfigurationOut, ScheduleSummaryOut };
export type Frequency = ActionScheduleOut["frequency"];

export const FREQUENCY_LABEL: Record<Frequency, string> = { daily: "Daily", weekly: "Weekly", monthly: "Monthly" };
/** ISO weekdays, Monday 1 to Sunday 7, as the actions service stores them. */
export const WEEKDAYS: { day: number; short: string; long: string }[] = [
  { day: 1, short: "Mon", long: "Monday" },
  { day: 2, short: "Tue", long: "Tuesday" },
  { day: 3, short: "Wed", long: "Wednesday" },
  { day: 4, short: "Thu", long: "Thursday" },
  { day: 5, short: "Fri", long: "Friday" },
  { day: 6, short: "Sat", long: "Saturday" },
  { day: 7, short: "Sun", long: "Sunday" },
];

export type ScheduleQuery = {
  status: "active" | "archived";
  search: string;
  frequency: Frequency | "";
  locationId: string;
  page: number;
  size: number;
};

export function listSchedules(client: ActionsClient, q: ScheduleQuery, signal: AbortSignal): Promise<PageActionScheduleOut> {
  return unwrap(
    listSchedulesApiActionsActionSchedulesGet({
      client,
      signal,
      query: {
        status: q.status,
        search: q.search || undefined,
        frequency: q.frequency || undefined,
        locationId: q.locationId || undefined,
        page: q.page,
        size: q.size,
      },
    }),
  );
}

export function scheduleSummary(client: ActionsClient, signal: AbortSignal): Promise<ScheduleSummaryOut> {
  return unwrap(summaryApiActionsActionSchedulesSummaryGet({ client, signal }));
}

export function scheduleCalendar(client: ActionsClient, from: string, to: string, signal: AbortSignal): Promise<ScheduleCalendarOut> {
  return unwrap(scheduleCalendarApiActionsActionSchedulesCalendarGet({ client, signal, query: { from, to } }));
}

export function saveSchedule(client: ActionsClient, body: ActionScheduleIn, id?: string): Promise<ActionScheduleOut> {
  return unwrap(
    id
      ? updateScheduleApiActionsActionSchedulesScheduleIdPut({ client, path: { schedule_id: id }, body })
      : createScheduleApiActionsActionSchedulesPost({ client, body }),
  );
}

export function setScheduleArchived(client: ActionsClient, id: string, archived: boolean): Promise<ActionScheduleOut> {
  const path = { schedule_id: id };
  return unwrap(
    archived
      ? archiveScheduleApiActionsActionSchedulesScheduleIdArchivePost({ client, path })
      : restoreScheduleApiActionsActionSchedulesScheduleIdRestorePost({ client, path }),
  );
}

export type SchedulePicks = {
  configurations: ScheduleConfigurationOut[];
  locations: { id: string; name: string; code: string; companyName: string }[];
  people: { id: string; name: string; email: string | null }[];
};

/** What the schedule editor chooses from: active configurations, locations in scope and people. */
export async function loadSchedulePicks(clients: { actions: ActionsClient; platform: PlatformClient }, signal: AbortSignal): Promise<SchedulePicks> {
  const [configurations, picks] = await Promise.all([
    unwrap(scheduleConfigurationsApiActionsActionSchedulesConfigurationsGet({ client: clients.actions, signal })),
    unwrap(actionSchedulePicksApiPlatformActionSchedulePicksGet({ client: clients.platform, signal })),
  ]);
  return {
    configurations,
    locations: picks.locations.map((l) => ({ id: l.id, name: l.name, code: l.code ?? "", companyName: l.companyName })),
    people: picks.users.map((p) => ({ id: p.id, name: p.name, email: p.email ?? null })),
  };
}

/** Today's date in the browser, YYYY-MM-DD. */
export function today(now: Date = new Date()): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

/** The first and last day of the month that holds `day` (YYYY-MM-DD). */
export function monthOf(day: string): { from: string; to: string } {
  const [y, m] = day.split("-").map(Number) as [number, number];
  const last = new Date(Date.UTC(y, m, 0)).getUTCDate();
  const mm = String(m).padStart(2, "0");
  return { from: `${y}-${mm}-01`, to: `${y}-${mm}-${String(last).padStart(2, "0")}` };
}

/** The month before or after the one that holds `day`, as its first day. */
export function shiftMonth(day: string, by: number): string {
  const [y, m] = day.split("-").map(Number) as [number, number];
  const d = new Date(Date.UTC(y, m - 1 + by, 1));
  return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}-01`;
}
