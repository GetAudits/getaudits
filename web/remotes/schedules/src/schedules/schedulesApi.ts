import type { SchedulesClient } from "../api/client";
import { unwrap } from "../api/errors";
import { listSchedulesApiSchedulesSchedulesGet } from "../api/generated/schedules/sdk.gen";
import type { PageScheduleOut, ScheduleOut } from "../api/generated/schedules/types.gen";

export type { ScheduleOut };

export type ScheduleQuery = { page: number; size: number; search: string; status: "active" | "archived" };

export function listSchedules(client: SchedulesClient, q: ScheduleQuery, signal: AbortSignal): Promise<PageScheduleOut> {
  return unwrap(
    listSchedulesApiSchedulesSchedulesGet({
      client,
      signal,
      query: { page: q.page, size: q.size, status: q.status, search: q.search || undefined },
    }),
  );
}
