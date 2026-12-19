import type { PlatformClient } from "../api/client";
import { unwrap } from "../api/errors";
import { schedulePicksApiPlatformSchedulePicksGet } from "../api/generated/platform/sdk.gen";
import type { Person } from "../api/generated/schedules/types.gen";

/** People the user may assign in a company (platform `GET /schedule-picks`, plan A6). */
export async function loadPeople(platform: PlatformClient, companyId: string, signal: AbortSignal): Promise<Person[]> {
  const picks = await unwrap(schedulePicksApiPlatformSchedulePicksGet({ client: platform, signal, query: { companyId } }));
  return picks.users.map((p) => ({ id: p.id, name: p.name }));
}
