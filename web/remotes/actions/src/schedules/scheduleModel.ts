import type { ActionScheduleIn, ActionScheduleOut, Frequency, SchedulePicks } from "./schedulesApi";

/** The editor's state: every field as the form holds it. */
export type ScheduleDraft = {
  title: string;
  description: string;
  configurationId: string;
  locationId: string;
  assigneeIds: string[];
  priorityId: string;
  frequency: Frequency;
  weekdays: number[];
  monthDay: string;
  startDate: string;
  endDate: string;
  leadDays: string;
};

export type ScheduleProblems = Partial<Record<"title" | "configurationId" | "locationId" | "weekdays" | "monthDay" | "startDate" | "endDate" | "leadDays" | "assigneeIds" | "priorityId", string>>;

export function newSchedule(picks: SchedulePicks, startDate: string): ScheduleDraft {
  const configuration = picks.configurations[0];
  return {
    title: "",
    description: "",
    configurationId: configuration?.id ?? "",
    locationId: picks.locations.length === 1 ? picks.locations[0]!.id : "",
    assigneeIds: [],
    priorityId: configuration?.priorities.find((p) => p.isDefault)?.id ?? "",
    frequency: "weekly",
    weekdays: [1],
    monthDay: "1",
    startDate,
    endDate: "",
    leadDays: "0",
  };
}

export function fromSchedule(s: ActionScheduleOut): ScheduleDraft {
  return {
    title: s.title,
    description: s.description,
    configurationId: s.configurationId,
    locationId: s.locationId,
    assigneeIds: s.assignees.map((a) => a.id),
    priorityId: s.priorityId ?? "",
    frequency: s.frequency,
    weekdays: s.weekdays.length ? s.weekdays : [1],
    monthDay: String(s.monthDay ?? 1),
    startDate: s.startDate,
    endDate: s.endDate ?? "",
    leadDays: String(s.leadDays),
  };
}

const WHOLE = /^\d+$/;

/** The same rules the actions service applies, checked before sending (FR-009-29). */
export function scheduleProblems(d: ScheduleDraft): ScheduleProblems {
  const p: ScheduleProblems = {};
  if (!d.title.trim()) p.title = "Enter a title.";
  else if (d.title.trim().length > 200) p.title = "Use at most 200 characters.";
  if (!d.configurationId) p.configurationId = "Choose an action configuration.";
  if (!d.locationId) p.locationId = "Choose a location.";
  if (d.assigneeIds.length > 20) p.assigneeIds = "Choose at most 20 assignees.";
  if (d.frequency === "weekly" && d.weekdays.length === 0) p.weekdays = "Choose at least one day of the week.";
  if (d.frequency === "monthly" && (!WHOLE.test(d.monthDay) || Number(d.monthDay) < 1 || Number(d.monthDay) > 31)) {
    p.monthDay = "Enter a day from 1 to 31.";
  }
  if (!d.startDate) p.startDate = "Choose the start date.";
  if (d.endDate && d.startDate && d.endDate < d.startDate) p.endDate = "The end date must be on or after the start date.";
  if (!WHOLE.test(d.leadDays) || Number(d.leadDays) > 30) p.leadDays = "Enter 0 to 30 days.";
  return p;
}

export function toScheduleIn(d: ScheduleDraft): ActionScheduleIn {
  return {
    title: d.title.trim(),
    description: d.description,
    configurationId: d.configurationId,
    locationId: d.locationId,
    assigneeIds: d.assigneeIds,
    priorityId: d.priorityId || null,
    frequency: d.frequency,
    weekdays: d.frequency === "weekly" ? [...d.weekdays].sort((a, b) => a - b) : [],
    monthDay: d.frequency === "monthly" ? Number(d.monthDay) : null,
    startDate: d.startDate,
    endDate: d.endDate || null,
    leadDays: Number(d.leadDays),
  };
}

/** A server refusal mapped to the field it names, when it names one. */
export function fieldOfProblem(details: unknown): keyof ScheduleProblems | null {
  const field = (details as { field?: unknown } | null)?.field;
  const known = ["configurationId", "locationId", "assigneeIds", "priorityId"];
  return typeof field === "string" && known.includes(field) ? (field as keyof ScheduleProblems) : null;
}
