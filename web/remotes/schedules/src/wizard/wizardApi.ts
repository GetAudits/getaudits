import type { FormsClient, PlatformClient, SchedulesClient } from "../api/client";
import { unwrap } from "../api/errors";
import { publishedApiFormsPublishedGet } from "../api/generated/forms/sdk.gen";
import {
  lookupsApiPlatformLookupsGet,
  responsibleUsersApiPlatformUsersResponsibleGet,
  schedulePicksApiPlatformSchedulePicksGet,
} from "../api/generated/platform/sdk.gen";
import {
  createScheduleApiSchedulesSchedulesPost,
  editScheduleApiSchedulesSchedulesScheduleIdPut,
  getScheduleApiSchedulesSchedulesScheduleIdGet,
  previewApiSchedulesSchedulesPreviewPost,
} from "../api/generated/schedules/sdk.gen";
import type { PreviewOut, ScheduleIn, ScheduleOut } from "../api/generated/schedules/types.gen";
import type { Lists, PickChecklist, TagOption } from "./wizardModel";

/** The platform's label for a tag; uncategorised tags carry their name alone (repo/tags.py). */
export function tagLabel(categoryName: string, name: string): string {
  return categoryName === "Uncategorised" ? name : `${categoryName}: ${name}`;
}

const PAGE = 100;
/** Published checklists are read whole for the picker; more than this many is refused clearly. */
const MAX_CHECKLIST_PAGES = 20;

async function allPublished(forms: FormsClient, signal: AbortSignal): Promise<PickChecklist[]> {
  const out: PickChecklist[] = [];
  for (let page = 1; page <= MAX_CHECKLIST_PAGES; page += 1) {
    const res = await unwrap(publishedApiFormsPublishedGet({ client: forms, signal, query: { page, size: PAGE } }));
    out.push(
      ...res.items.map((c) => ({ id: c.checklistId, name: c.name, departmentIds: c.departmentIds, tagIds: c.tagIds })),
    );
    if (out.length >= res.total || res.items.length < PAGE) return out;
  }
  return out;
}

/** Everything the Details step offers for one company (plan A6, T11). */
export async function loadLists(
  clients: { platform: PlatformClient; forms: FormsClient },
  companyId: string,
  signal: AbortSignal,
): Promise<Lists> {
  const [picks, lookups, checklists] = await Promise.all([
    unwrap(schedulePicksApiPlatformSchedulePicksGet({ client: clients.platform, signal, query: { companyId } })),
    unwrap(lookupsApiPlatformLookupsGet({ client: clients.platform, signal, query: { kinds: "tags" } })),
    allPublished(clients.forms, signal),
  ]);
  const tags: TagOption[] = (lookups.tags ?? []).map((t) => ({ id: t.id, label: tagLabel(t.categoryName, t.name) }));
  const used = (labels: string[][]) => {
    const all = new Set(labels.flat());
    return tags.filter((t) => all.has(t.label));
  };
  return {
    locations: picks.locations,
    people: picks.users,
    checklists,
    locationTags: used(picks.locations.map((l) => l.tags)),
    userTags: used(picks.users.map((p) => p.tags)),
  };
}

/** Location id to the ids of the users responsible for it (FR-004-04). */
export async function loadResponsible(
  platform: PlatformClient,
  locationIds: string[],
  signal: AbortSignal,
): Promise<Record<string, string[]>> {
  if (locationIds.length === 0) return {};
  const res = await unwrap(
    responsibleUsersApiPlatformUsersResponsibleGet({ client: platform, signal, query: { locationIds } }),
  );
  return Object.fromEntries(res.items.map((i) => [i.locationId, i.users.map((u) => u.id)]));
}

export function previewSchedule(client: SchedulesClient, body: ScheduleIn, signal: AbortSignal): Promise<PreviewOut> {
  return unwrap(previewApiSchedulesSchedulesPreviewPost({ client, signal, body }));
}

export function getSchedule(client: SchedulesClient, id: string, signal: AbortSignal): Promise<ScheduleOut> {
  return unwrap(getScheduleApiSchedulesSchedulesScheduleIdGet({ client, signal, path: { schedule_id: id } }));
}

/** Create, or with `id` save the whole series (FR-004-01, FR-004-11). */
export function saveSchedule(client: SchedulesClient, body: ScheduleIn, id?: string): Promise<ScheduleOut> {
  return id
    ? unwrap(editScheduleApiSchedulesSchedulesScheduleIdPut({ client, body, path: { schedule_id: id } }))
    : unwrap(createScheduleApiSchedulesSchedulesPost({ client, body }));
}
