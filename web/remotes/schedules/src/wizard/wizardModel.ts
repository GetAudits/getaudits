import type { Resolved, Rule, ScheduleIn, ScheduleOut } from "../api/generated/schedules/types.gen";

/** A location the author may pick (platform `GET /schedule-picks`). */
export type PickLocation = { id: string; name: string; code?: string; timeZone: string; companyId: string; tags: string[] };
/** A person the author may assign; `tags` are labels, as people carry them. */
export type PickPerson = { id: string; name: string; email?: string | null; tags: string[] };
/** A published checklist the author may see (forms `GET /published`). */
export type PickChecklist = { id: string; name: string; departmentIds: string[]; tagIds: string[] };
/** A tag from the catalogue, with the label records carry ("Category: Tag"). */
export type TagOption = { id: string; label: string };

export type Kind = Rule["kind"];
export type MonthMode = "day" | "nth";

/** Everything the four steps edit. Durations are whole minutes; times are "HH:MM". */
export type Draft = {
  companyId: string;
  companyName: string;
  title: string;
  titleEdited: boolean;
  category: string;
  description: string;
  locationTagIds: string[];
  locationIds: string[];
  departmentIds: string[];
  checklistIds: string[];
  userIds: string[];
  userTagIds: string[];
  assigneeMode: "any" | "each";
  responsibleOnly: boolean;
  kind: Kind;
  interval: number;
  start: string;
  weekdays: number[];
  monthMode: MonthMode;
  monthDay: number;
  nth: number;
  weekday: number;
  month: number;
  end: "never" | "until" | "count";
  until: string;
  count: number;
  startTime: string;
  durationMinutes: number;
  dueSoonMinutes: number;
  remindBeforeStartMinutes: number[];
  remindBeforeEndMinutes: number[];
  lockDefault: boolean;
  lateMinutes: number;
};

export const STEPS = ["Details", "Configuration", "Reminders and access", "Review"] as const;
export const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
export const MONTHS = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];
export const ORDINALS: { value: number; label: string }[] = [
  { value: 1, label: "First" },
  { value: 2, label: "Second" },
  { value: 3, label: "Third" },
  { value: 4, label: "Fourth" },
  { value: -1, label: "Last" },
];
/** Reminder and lead time choices, in minutes (FR-004-07). */
export const LEAD_TIMES: { value: number; label: string }[] = [
  { value: 15, label: "15 minutes" },
  { value: 30, label: "30 minutes" },
  { value: 60, label: "1 hour" },
  { value: 120, label: "2 hours" },
  { value: 240, label: "4 hours" },
  { value: 720, label: "12 hours" },
  { value: 1440, label: "1 day" },
  { value: 2880, label: "2 days" },
  { value: 10080, label: "1 week" },
];

/** Monday is 0, as the service counts (recurrence.py). */
export function weekdayOf(isoDate: string): number {
  const [y, m, d] = isoDate.split("-").map(Number);
  return (new Date(Date.UTC(y!, m! - 1, d!)).getUTCDay() + 6) % 7;
}

export function emptyDraft(company: { id: string; name: string }, today: string): Draft {
  const [, m, d] = today.split("-").map(Number);
  return {
    companyId: company.id,
    companyName: company.name,
    title: "",
    titleEdited: false,
    category: "",
    description: "",
    locationTagIds: [],
    locationIds: [],
    departmentIds: [],
    checklistIds: [],
    userIds: [],
    userTagIds: [],
    assigneeMode: "any",
    responsibleOnly: false,
    kind: "weekly",
    interval: 1,
    start: today,
    weekdays: [weekdayOf(today)],
    monthMode: "day",
    monthDay: d!,
    nth: 1,
    weekday: weekdayOf(today),
    month: m!,
    end: "never",
    until: "",
    count: 10,
    startTime: "09:00",
    durationMinutes: 60,
    dueSoonMinutes: 1440,
    remindBeforeStartMinutes: [],
    remindBeforeEndMinutes: [],
    lockDefault: false,
    lateMinutes: 0,
  };
}

/** Prefill from a saved schedule: "edit" keeps its dates; "clone" starts from today (FR-004-11). */
export function fromSchedule(s: ScheduleOut, mode: "edit" | "clone", today: string): Draft {
  const base = emptyDraft({ id: s.companyId, name: s.companyName }, today);
  const r = s.rule;
  const start = mode === "clone" && r.start < today ? today : r.start;
  return {
    ...base,
    title: s.titleEdited ? s.title : "",
    titleEdited: s.titleEdited,
    category: s.category,
    description: s.description,
    locationTagIds: [...(s.locationPicks.tagIds ?? [])],
    locationIds: [...(s.locationPicks.locationIds ?? [])],
    departmentIds: [...(s.checklistPicks.departmentIds ?? [])],
    checklistIds: [...(s.checklistPicks.checklistIds ?? [])],
    userIds: [...(s.assigneePicks.userIds ?? [])],
    userTagIds: [...(s.assigneePicks.tagIds ?? [])],
    assigneeMode: s.assigneeMode === "each" ? "each" : "any",
    responsibleOnly: s.responsibleOnly,
    kind: r.kind,
    interval: r.interval ?? 1,
    start,
    weekdays: r.weekdays?.length ? [...r.weekdays] : base.weekdays,
    monthMode: r.kind === "monthly" && r.nth != null ? "nth" : "day",
    monthDay: r.monthDay ?? base.monthDay,
    nth: r.nth ?? 1,
    weekday: r.weekday ?? base.weekday,
    month: r.month ?? base.month,
    end: r.end ?? "never",
    until: r.until && r.until >= start ? r.until : "",
    count: r.count ?? 10,
    startTime: s.startTime,
    durationMinutes: s.durationMinutes,
    dueSoonMinutes: s.dueSoonMinutes,
    remindBeforeStartMinutes: [...s.remindBeforeStartMinutes],
    remindBeforeEndMinutes: [...s.remindBeforeEndMinutes],
    lockDefault: s.lockDefault,
    lateMinutes: s.lateMinutes,
  };
}

export function toRule(d: Draft): Rule {
  const rule: Rule = { kind: d.kind, interval: d.kind === "once" ? 1 : d.interval, start: d.start, end: "never" };
  if (d.kind === "weekly") rule.weekdays = [...d.weekdays].sort((a, b) => a - b);
  if (d.kind === "monthly") {
    if (d.monthMode === "day") rule.monthDay = d.monthDay;
    else {
      rule.nth = d.nth;
      rule.weekday = d.weekday;
    }
  }
  if (d.kind === "yearly") {
    rule.month = d.month;
    rule.monthDay = d.monthDay;
  }
  if (d.kind !== "once") {
    rule.end = d.end;
    if (d.end === "until") rule.until = d.until;
    if (d.end === "count") rule.count = d.count;
  }
  return rule;
}

/** "HH:MM" plus minutes, as the window's end, with "(+1d)" when it ends on a later day (FR-004-05). */
export function windowEnd(startTime: string, minutes: number): string {
  const [h, m] = startTime.split(":").map(Number);
  const total = h! * 60 + m! + minutes;
  const days = Math.floor(total / 1440);
  const rest = total % 1440;
  const text = `${String(Math.floor(rest / 60)).padStart(2, "0")}:${String(rest % 60).padStart(2, "0")}`;
  return days > 0 ? `${text} (+${days}d)` : text;
}

export type Lists = {
  locations: PickLocation[];
  people: PickPerson[];
  checklists: PickChecklist[];
  locationTags: TagOption[];
  userTags: TagOption[];
};

/**
 * Picks to the exact lists the service stores (plan A6): tags to the locations and people that
 * carry them, departments to their checklists. `responsible` maps a location to the users
 * responsible for it (platform `GET /users/responsible`), used only with "responsible only".
 */
export function resolvePicks(d: Draft, lists: Lists, responsible?: Record<string, string[]>): Resolved {
  const labels = (ids: string[], options: TagOption[]) =>
    new Set(options.filter((t) => ids.includes(t.id)).map((t) => t.label));
  const locLabels = labels(d.locationTagIds, lists.locationTags);
  const locations = lists.locations.filter(
    (l) => d.locationIds.includes(l.id) || l.tags.some((t) => locLabels.has(t)),
  );
  const checklists = lists.checklists.filter(
    (c) => d.checklistIds.includes(c.id) || c.departmentIds.some((id) => d.departmentIds.includes(id)),
  );
  const userLabels = labels(d.userTagIds, lists.userTags);
  const people = lists.people.filter((p) => d.userIds.includes(p.id) || p.tags.some((t) => userLabels.has(t)));
  const out: Resolved = {
    locations: locations.map((l) => ({ id: l.id, name: l.name, timeZone: l.timeZone, companyId: l.companyId })),
    checklists: checklists.map((c) => ({ id: c.id, name: c.name, departmentIds: c.departmentIds, tagIds: c.tagIds })),
    assignees: people.map((p) => ({ id: p.id, name: p.name })),
  };
  if (d.responsibleOnly) {
    const chosen = new Set(people.map((p) => p.id));
    out.assigneesByLocation = Object.fromEntries(
      locations.map((l) => [l.id, (responsible?.[l.id] ?? []).filter((id) => chosen.has(id))]),
    );
  }
  return out;
}

export function toBody(d: Draft, resolved: Resolved): ScheduleIn {
  return {
    companyId: d.companyId,
    companyName: d.companyName,
    title: d.titleEdited ? d.title.trim() : "",
    category: d.category.trim(),
    description: d.description,
    locationPicks: { tagIds: d.locationTagIds, locationIds: d.locationIds },
    checklistPicks: { departmentIds: d.departmentIds, checklistIds: d.checklistIds },
    assigneePicks: { userIds: d.userIds, tagIds: d.userTagIds },
    assigneeMode: d.assigneeMode,
    responsibleOnly: d.responsibleOnly,
    rule: toRule(d),
    startTime: d.startTime,
    durationMinutes: d.durationMinutes,
    dueSoonMinutes: d.dueSoonMinutes,
    remindBeforeStartMinutes: d.remindBeforeStartMinutes,
    remindBeforeEndMinutes: d.remindBeforeEndMinutes,
    lockDefault: d.lockDefault,
    lateMinutes: d.lateMinutes,
    resolved,
  };
}

/** Field to message for one step; empty when the step can be left. */
export function stepErrors(step: number, d: Draft, resolved: Resolved): Record<string, string> {
  const e: Record<string, string> = {};
  if (step === 0) {
    if (!d.companyId) e.company = "Choose a company";
    if (d.titleEdited && !d.title.trim()) e.title = "Enter a title, or clear the field to use the suggested one";
    if (d.title.length > 200) e.title = "Use 200 characters or fewer";
    if (d.category.length > 100) e.category = "Use 100 characters or fewer";
    if (!resolved.locations?.length) e.locations = "Choose at least one location";
    if (!resolved.checklists?.length) e.checklists = "Choose at least one checklist";
    if (!resolved.assignees?.length) e.assignees = "Choose at least one assignee";
  }
  if (step === 1) {
    if (!d.start) e.start = "Choose a start date";
    if (d.kind !== "once" && (!Number.isInteger(d.interval) || d.interval < 1 || d.interval > 99))
      e.interval = "Enter a whole number from 1 to 99";
    if (d.kind === "weekly" && d.weekdays.length === 0) e.weekdays = "Choose at least one weekday";
    if ((d.kind === "monthly" && d.monthMode === "day") || d.kind === "yearly") {
      if (!Number.isInteger(d.monthDay) || d.monthDay < 1 || d.monthDay > 31) e.monthDay = "Enter a day from 1 to 31";
    }
    if (d.kind !== "once" && d.end === "until" && (!d.until || d.until < d.start))
      e.until = "Choose an end date on or after the start date";
    if (d.kind !== "once" && d.end === "count" && (!Number.isInteger(d.count) || d.count < 1 || d.count > 999))
      e.count = "Enter a whole number from 1 to 999";
    if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(d.startTime)) e.startTime = "Enter a time as HH:MM";
    if (!Number.isInteger(d.durationMinutes) || d.durationMinutes < 15 || d.durationMinutes > 10080)
      e.duration = "Enter a duration from 15 minutes to 7 days";
  }
  return e;
}
