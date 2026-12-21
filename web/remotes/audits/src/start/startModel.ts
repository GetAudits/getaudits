/**
 * Start screen rules as pure functions (005 T12; FR-005-01 to 07; plan A8): which checklists are
 * available at a location, how they group by department, today's date at a location and what the
 * setup fields still need. The audits service checks scope again on Start.
 */
import type { SetupAnswer, StartableChecklist, StartIn } from "../api/generated/audits/types.gen";
import type { AuditPicksOut, SetupField } from "../api/generated/platform/types.gen";

export type { SetupField, StartableChecklist };
export type PickLocation = AuditPicksOut["locations"][number];
export type Rule = AuditPicksOut["rules"][number];
export type Mode = "location" | "checklist";

/** A choice a user made on the start screen; empty strings mean "not chosen". */
export type StartChoices = {
  mode: Mode;
  companyId: string;
  locationId: string;
  checklistId: string;
  auditDate: string;
  /** True once the user picked a date, so a new location no longer resets it. */
  dateChosen: boolean;
  auditorId: string;
  setup: Record<string, SetupValue>;
  occurrenceId: string;
  /** 009 FR-009-26: the person seen, when the checklist asks for one. */
  personSeenId: string;
};

export type SetupValue = string | string[];

function matches(rule: Rule, c: StartableChecklist): boolean {
  return (
    rule.checklistIds.includes(c.id) ||
    c.departmentIds.some((d) => rule.departmentIds.includes(d)) ||
    c.tagIds.some((t) => rule.tagIds.includes(t))
  );
}

/**
 * 002 FR-002-43: a checklist that an active association matches is available only at that
 * association's locations (and company, when it names one); one no association matches is
 * available everywhere the user's scope allows.
 */
export function available(c: StartableChecklist, location: PickLocation, rules: Rule[]): boolean {
  const applying = rules.filter((r) => matches(r, c));
  if (applying.length === 0) return true;
  return applying.some(
    (r) => r.locationIds.includes(location.id) && (!r.companyId || r.companyId === location.companyId),
  );
}

/** Locations where the checklist is available. */
export function locationsFor(c: StartableChecklist | undefined, locations: PickLocation[], rules: Rule[]): PickLocation[] {
  return c ? locations.filter((l) => available(c, l, rules)) : locations;
}

/** Checklists available at the location. */
export function checklistsFor(
  checklists: StartableChecklist[],
  location: PickLocation | undefined,
  rules: Rule[],
): StartableChecklist[] {
  return location ? checklists.filter((c) => available(c, location, rules)) : checklists;
}

export type Group = { key: string; name: string; checklists: StartableChecklist[] };

/**
 * FR-005-02: checklists by department, named, with "No department" last; a checklist in two
 * departments shows in both. `search` matches the checklist name, case ignored.
 */
export function groupByDepartment(
  checklists: StartableChecklist[],
  departmentName: (id: string) => string,
  search = "",
): Group[] {
  const needle = search.trim().toLowerCase();
  const groups = new Map<string, Group>();
  const add = (key: string, name: string, c: StartableChecklist) => {
    const group = groups.get(key) ?? { key, name, checklists: [] };
    group.checklists.push(c);
    groups.set(key, group);
  };
  for (const c of checklists) {
    if (needle && !c.name.toLowerCase().includes(needle)) continue;
    if (c.departmentIds.length === 0) add("", "No department", c);
    for (const d of c.departmentIds) add(d, departmentName(d), c);
  }
  const byName = (a: { name: string }, b: { name: string }) => a.name.localeCompare(b.name);
  const list = [...groups.values()].map((g) => ({ ...g, checklists: [...g.checklists].sort(byName) }));
  return list.sort((a, b) => (a.key === "" ? 1 : b.key === "" ? -1 : byName(a, b)));
}

/** Today as `YYYY-MM-DD` in a time zone (FR-005-03); an unknown zone uses UTC. */
export function todayIn(timeZone: string, now: Date = new Date()): string {
  let zone = "UTC";
  try {
    new Intl.DateTimeFormat("en-CA", { timeZone });
    zone = timeZone;
  } catch {
    // keep UTC
  }
  const parts = new Intl.DateTimeFormat("en-CA", { timeZone: zone, year: "numeric", month: "2-digit", day: "2-digit" }).formatToParts(now);
  const get = (type: string) => parts.find((p) => p.type === type)?.value ?? "";
  return `${get("year")}-${get("month")}-${get("day")}`;
}

function empty(value: SetupValue | undefined): boolean {
  return value === undefined || (Array.isArray(value) ? value.length === 0 : value.trim() === "");
}

const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s.]{2,}$/;

/** Field id to the message to show, for mandatory or badly formed setup answers (FR-005-04). */
export function setupErrors(fields: SetupField[], values: Record<string, SetupValue>): Record<string, string> {
  const out: Record<string, string> = {};
  for (const f of fields) {
    const value = values[f.id];
    const label = f.displayName || f.fieldName;
    if (empty(value)) {
      if (f.mandatory) out[f.id] = `${label} is required`;
      continue;
    }
    if (f.fieldType === "number" && Number.isNaN(Number(value))) out[f.id] = `${label} must be a number`;
    if (f.fieldType === "email" && !EMAIL.test(String(value).trim())) out[f.id] = `${label} must be an email address`;
  }
  return out;
}

/** A setup field's starting value: its default, split for multiple choice. */
export function setupDefault(f: SetupField): SetupValue {
  if (f.fieldType === "multi_choice") return f.defaultValue ? f.defaultValue.split(",").map((s) => s.trim()).filter(Boolean) : [];
  return f.defaultValue ?? "";
}

/** Setup answers to send: filled fields only, numbers as numbers, text trimmed (FR-005-04). */
export function setupAnswers(fields: SetupField[], values: Record<string, SetupValue>): SetupAnswer[] {
  return fields
    .filter((f) => !empty(values[f.id]))
    .map((f) => {
      const raw = values[f.id]!;
      const value = f.fieldType === "number" ? Number(raw) : Array.isArray(raw) ? raw : raw.trim();
      return {
        fieldId: f.id,
        fieldName: f.displayName || f.fieldName,
        fieldType: f.fieldType as SetupAnswer["fieldType"],
        value,
      };
    });
}

/** The Start request (plan A8): copies of the location and setup field names go with the ids. */
export function startBody(
  choices: StartChoices,
  context: {
    companyName: string;
    location: PickLocation;
    auditorName: string;
    fields: SetupField[];
  },
): StartIn {
  const setup = setupAnswers(context.fields, choices.setup);
  return {
    companyId: choices.companyId,
    companyName: context.companyName,
    location: {
      id: context.location.id,
      code: context.location.code ?? "",
      name: context.location.name,
      timeZone: context.location.timeZone,
    },
    checklistId: choices.checklistId,
    auditDate: choices.auditDate || null,
    auditorId: choices.auditorId,
    auditorName: context.auditorName,
    setup,
    occurrenceId: choices.occurrenceId || null,
    personSeenId: choices.personSeenId || null,
  };
}

/** What the person seen question needs, from the checklist's setting (FR-009-26). */
export function personSeenProblem(
  setting: StartableChecklist["personSeen"],
  personSeenId: string,
  offered: readonly { id: string }[],
): string | null {
  if (!setting || setting === "off") return null;
  if (personSeenId && !offered.some((p) => p.id === personSeenId)) return "Choose a person seen at this location";
  if (setting === "required" && !personSeenId) return "Choose the person seen";
  return null;
}

/** Choices from a link such as the schedules panel's (FR-005-06): `?occurrence=&companyId=&...`. */
export function choicesFromLink(params: URLSearchParams): Partial<StartChoices> {
  const id = (key: string) => {
    const value = params.get(key) ?? "";
    return /^[0-9a-f]{32}$/.test(value) ? value : "";
  };
  const date = params.get("date") ?? "";
  const out: Partial<StartChoices> = {};
  if (id("occurrence")) out.occurrenceId = id("occurrence");
  if (id("companyId")) out.companyId = id("companyId");
  if (id("locationId")) out.locationId = id("locationId");
  if (id("checklistId")) out.checklistId = id("checklistId");
  if (/^\d{4}-\d{2}-\d{2}$/.test(date)) {
    out.auditDate = date;
    out.dateChosen = true;
  }
  return out;
}
