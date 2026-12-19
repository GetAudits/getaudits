import type { SchedulesClient } from "../api/client";
import { unwrap } from "../api/errors";
import {
  archiveScheduleApiSchedulesSchedulesScheduleIdArchivePost,
  editOccurrenceApiSchedulesOccurrencesOccurrenceIdPut,
  getOccurrenceApiSchedulesOccurrencesOccurrenceIdGet,
  lockApiSchedulesOccurrencesOccurrenceIdLockPost,
  occurrenceActivityApiSchedulesOccurrencesOccurrenceIdActivityGet,
  reassignApiSchedulesOccurrencesOccurrenceIdReassignPost,
  restoreScheduleApiSchedulesSchedulesScheduleIdRestorePost,
  scheduleActivityApiSchedulesSchedulesScheduleIdActivityGet,
  skipApiSchedulesOccurrencesOccurrenceIdSkipPost,
  splitApiSchedulesOccurrencesOccurrenceIdSplitPost,
  unlockApiSchedulesOccurrencesOccurrenceIdUnlockPost,
} from "../api/generated/schedules/sdk.gen";
import type {
  ActivityOut,
  OccurrenceDetail,
  OccurrenceEditIn,
  OccurrenceOut,
  Person,
  ScheduleIn,
  ScheduleOut,
} from "../api/generated/schedules/types.gen";
import { localParts } from "./occurrencesApi";

/** YYYY-MM-DD and HH:MM of an instant in a time zone. */
export function zoneDateTime(iso: string, timeZone: string): { date: string; time: string } {
  const at = new Date(iso);
  const date = new Intl.DateTimeFormat("en-CA", { timeZone, year: "numeric", month: "2-digit", day: "2-digit" }).format(at);
  return { date, time: localParts(iso, timeZone).time };
}

/** Statuses an occurrence can still be changed in: it has not started (FR-004-14 to 17). */
export const CHANGEABLE: ReadonlySet<OccurrenceOut["status"]> = new Set(["to_do", "due_soon", "missed"]);

const path = (id: string) => ({ occurrence_id: id });

export const getOccurrence = (client: SchedulesClient, id: string, signal?: AbortSignal): Promise<OccurrenceDetail> =>
  unwrap(getOccurrenceApiSchedulesOccurrencesOccurrenceIdGet({ client, signal, path: path(id) }));

export const skipOccurrence = (client: SchedulesClient, id: string, reason: string) =>
  unwrap(skipApiSchedulesOccurrencesOccurrenceIdSkipPost({ client, path: path(id), body: { reason } }));

export const lockOccurrence = (client: SchedulesClient, id: string, locked: boolean) =>
  locked
    ? unwrap(lockApiSchedulesOccurrencesOccurrenceIdLockPost({ client, path: path(id) }))
    : unwrap(unlockApiSchedulesOccurrencesOccurrenceIdUnlockPost({ client, path: path(id) }));

export const reassignOccurrence = (client: SchedulesClient, id: string, assignees: Person[]) =>
  unwrap(reassignApiSchedulesOccurrencesOccurrenceIdReassignPost({ client, path: path(id), body: { assignees } }));

export const editOccurrence = (client: SchedulesClient, id: string, body: OccurrenceEditIn) =>
  unwrap(editOccurrenceApiSchedulesOccurrencesOccurrenceIdPut({ client, path: path(id), body }));

/** "Edit this and following events": a new schedule from this occurrence on (FR-004-14). */
export const splitOccurrence = (client: SchedulesClient, id: string, body: ScheduleIn): Promise<ScheduleOut> =>
  unwrap(splitApiSchedulesOccurrencesOccurrenceIdSplitPost({ client, path: path(id), body }));

export async function occurrenceActivity(client: SchedulesClient, id: string, signal: AbortSignal): Promise<ActivityOut[]> {
  const page = await unwrap(
    occurrenceActivityApiSchedulesOccurrencesOccurrenceIdActivityGet({ client, signal, path: path(id), query: { size: 50 } }),
  );
  return page.items;
}

export async function scheduleActivity(client: SchedulesClient, id: string, signal: AbortSignal): Promise<ActivityOut[]> {
  const page = await unwrap(
    scheduleActivityApiSchedulesSchedulesScheduleIdActivityGet({ client, signal, path: { schedule_id: id }, query: { size: 50 } }),
  );
  return page.items;
}

export const archiveSchedule = (client: SchedulesClient, id: string) =>
  unwrap(archiveScheduleApiSchedulesSchedulesScheduleIdArchivePost({ client, path: { schedule_id: id } }));

export const restoreSchedule = (client: SchedulesClient, id: string) =>
  unwrap(restoreScheduleApiSchedulesSchedulesScheduleIdRestorePost({ client, path: { schedule_id: id } }));

const ACTION_LABEL: Record<string, string> = {
  create: "Created",
  edit: "Edited",
  split:"Split into a new schedule",
  archive: "Archived",
  restore: "Restored",
  skip: "Skipped",
  lock: "Locked",
  unlock: "Unlocked",
  reassign: "Reassigned",
  import: "Imported",
  audit_started: "Audit started",
  audit_completed: "Audit completed",
};

/** A readable name for a logged action; unknown actions show as logged. */
export function actionLabel(action: string): string {
  return ACTION_LABEL[action] ?? action.replace(/_/g, " ");
}
