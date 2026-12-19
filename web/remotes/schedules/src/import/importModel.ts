import type { CompanyRef } from "@getaudits/host-contract";
import type { ScheduleIn } from "../api/generated/schedules/types.gen";
import { emptyDraft, resolvePicks, toBody, weekdayOf, type Draft, type Kind, type Lists } from "../wizard/wizardModel";

/** The template's columns (plan A12), in order. Lists inside a cell are separated by ";". */
export const COLUMNS = [
  "title",
  "category",
  "description",
  "company_code",
  "location_codes",
  "checklist_names",
  "assignee_emails",
  "mode",
  "frequency",
  "interval",
  "weekdays",
  "month_day",
  "start_date",
  "end_date",
  "start_time",
  "duration_minutes",
] as const;
export type Column = (typeof COLUMNS)[number];
export type RawRow = Record<Column, string>;

/** The service accepts at most this many rows in one import (schemas.ImportIn). */
export const MAX_ROWS = 500;

const EXAMPLE: RawRow = {
  title: "Weekly fire check",
  category: "Safety",
  description: "",
  company_code: "COMPANY-CODE",
  location_codes: "LOCATION-1;LOCATION-2",
  checklist_names: "Fire Safety",
  assignee_emails: "person@example.com",
  mode: "any",
  frequency: "weekly",
  interval: "1",
  weekdays: "Mon;Thu",
  month_day: "",
  start_date: "2027-01-04",
  end_date: "",
  start_time: "09:00",
  duration_minutes: "60",
};

function cell(value: string): string {
  return /[",\r\n]/.test(value) ? `"${value.replace(/"/g, '""')}"` : value;
}

/** The downloadable template: the header and one example row to overwrite. */
export function templateCsv(): string {
  return [COLUMNS.join(","), COLUMNS.map((c) => cell(EXAMPLE[c])).join(",")].join("\n");
}

/** RFC 4180 CSV: quoted cells may hold commas, line breaks and doubled quotes. Blank lines are dropped. */
export function parseCsv(text: string): string[][] {
  const src = text.startsWith("\uFEFF") ? text.slice(1) : text;
  const rows: string[][] = [];
  let row: string[] = [];
  let value = "";
  let quoted = false;
  const endRow = () => {
    row.push(value);
    if (row.some((v) => v.trim() !== "")) rows.push(row);
    row = [];
    value = "";
  };
  for (let i = 0; i < src.length; i += 1) {
    const ch = src[i]!;
    if (quoted) {
      if (ch === '"' && src[i + 1] === '"') {
        value += '"';
        i += 1;
      } else if (ch === '"') quoted = false;
      else value += ch;
    } else if (ch === '"') quoted = true;
    else if (ch === ",") {
      row.push(value);
      value = "";
    } else if (ch === "\n" || ch === "\r") {
      if (ch === "\r" && src[i + 1] === "\n") i += 1;
      endRow();
    } else value += ch;
  }
  endRow();
  return rows;
}

/** The file's rows by column name, or why the file as a whole cannot be read. */
export function readRows(text: string): { rows: RawRow[] } | { error: string } {
  const [header, ...body] = parseCsv(text);
  const names = (header ?? []).map((h) => h.trim().toLowerCase());
  const missing = COLUMNS.filter((c) => !names.includes(c));
  if (missing.length > 0) return { error: `Missing columns: ${missing.join(", ")}` };
  const unknown = names.filter((n) => n !== "" && !(COLUMNS as readonly string[]).includes(n));
  if (unknown.length > 0) return { error: `Unknown columns: ${unknown.join(", ")}` };
  if (body.length === 0) return { error: "The file has no rows to import" };
  if (body.length > MAX_ROWS) {
    return { error: `The file has ${body.length} rows; import at most ${MAX_ROWS} at a time` };
  }
  const rows = body.map((values) => {
    const raw = {} as RawRow;
    for (const c of COLUMNS) raw[c] = (values[names.indexOf(c)] ?? "").trim();
    return raw;
  });
  return { rows };
}

export type ImportContext = { companies: CompanyRef[]; lists: Record<string, Lists> };
export type BuiltRow = { number: number; raw: RawRow; body?: ScheduleIn; errors: string[] };

const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase();
const list = (value: string) => value.split(";").map((v) => v.trim()).filter((v) => v !== "");

function companyOf(code: string, companies: CompanyRef[]): CompanyRef | undefined {
  return companies.find((c) => same(c.code, code));
}

/** The companies a file's rows name, once each, for loading their lists. */
export function companiesIn(rows: RawRow[], companies: CompanyRef[]): CompanyRef[] {
  const out: CompanyRef[] = [];
  for (const row of rows) {
    const found = companyOf(row.company_code, companies);
    if (found && !out.includes(found)) out.push(found);
  }
  return out;
}

const KINDS: Kind[] = ["once", "daily", "weekly", "monthly", "yearly"];
const DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];

function wholeNumber(value: string, min: number, max: number): number | null {
  if (!/^\d+$/.test(value)) return null;
  const n = Number(value);
  return n >= min && n <= max ? n : null;
}

function realDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const d = new Date(`${value}T00:00:00Z`);
  return !Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === value;
}

function weekday(name: string): number | null {
  const key = name.toLowerCase();
  const found = DAYS.findIndex((d) => d === key || (key.length === 3 && d.startsWith(key)));
  return found >= 0 ? found : null;
}

/**
 * One row to the body the wizard would save (plan A12): codes, names and emails resolve against
 * what the author may pick in the row's company; every problem in the row is listed.
 */
export function buildRow(raw: RawRow, number: number, ctx: ImportContext): BuiltRow {
  const errors: string[] = [];
  if (raw.title.length > 200) errors.push("title must be at most 200 characters");
  if (raw.category.length > 100) errors.push("category must be at most 100 characters");
  if (raw.description.length > 2000) errors.push("description must be at most 2000 characters");

  let company: CompanyRef | undefined;
  if (raw.company_code === "") errors.push("company_code is required");
  else {
    company = companyOf(raw.company_code, ctx.companies);
    if (!company) errors.push(`company code ${raw.company_code} is not one of your companies`);
  }
  const lists = company ? ctx.lists[company.id] : undefined;

  const locationIds: string[] = [];
  const checklistIds: string[] = [];
  const userIds: string[] = [];
  if (list(raw.location_codes).length === 0) errors.push("location_codes needs at least one location code");
  if (list(raw.checklist_names).length === 0) errors.push("checklist_names needs at least one checklist");
  if (company && lists) {
    for (const code of list(raw.location_codes)) {
      const found = lists.locations.find((l) => l.code !== undefined && same(l.code, code));
      if (found) locationIds.push(found.id);
      else errors.push(`location code ${code} is not an active location you can schedule in ${company.name}`);
    }
    for (const name of list(raw.checklist_names)) {
      const found = lists.checklists.filter((c) => same(c.name, name));
      if (found.length === 1) checklistIds.push(found[0]!.id);
      else if (found.length > 1) errors.push(`checklist name ${name} matches more than one published checklist`);
      else errors.push(`checklist ${name} is not published`);
    }
    for (const email of list(raw.assignee_emails)) {
      const found = lists.people.find((p) => typeof p.email === "string" && same(p.email, email));
      if (found) userIds.push(found.id);
      else errors.push(`${email} is not a person you can assign`);
    }
  }

  const mode = raw.mode === "" ? "any" : raw.mode.toLowerCase();
  if (mode !== "any" && mode !== "each") errors.push("mode must be any or each");
  const kind = raw.frequency.toLowerCase() as Kind;
  const kindOk = KINDS.includes(kind);
  if (!kindOk) errors.push("frequency must be once, daily, weekly, monthly or yearly");
  const interval = raw.interval === "" ? 1 : wholeNumber(raw.interval, 1, 99);
  if (interval === null) errors.push("interval must be a whole number from 1 to 99");

  const weekdays: number[] = [];
  if (kind === "weekly") {
    for (const name of list(raw.weekdays)) {
      const day = weekday(name);
      if (day === null) errors.push(`weekdays: ${name} is not a day of the week`);
      else if (!weekdays.includes(day)) weekdays.push(day);
    }
  }
  const monthDay = raw.month_day === "" ? null : wholeNumber(raw.month_day, 1, 31);
  if (raw.month_day !== "" && monthDay === null) errors.push("month_day must be a whole number from 1 to 31");

  const startOk = realDate(raw.start_date);
  if (!startOk) errors.push("start_date must be a real date as YYYY-MM-DD");
  if (raw.end_date !== "") {
    if (!realDate(raw.end_date)) errors.push("end_date must be a real date as YYYY-MM-DD");
    else if (startOk && raw.end_date < raw.start_date) errors.push("end_date must be on or after start_date");
  }
  const timeOk = /^([01]\d|2[0-3]):[0-5]\d$/.test(raw.start_time);
  if (!timeOk) errors.push("start_time must be HH:MM, 00:00 to 23:59");
  const duration = wholeNumber(raw.duration_minutes, 15, 10080);
  if (duration === null) errors.push("duration_minutes must be a whole number from 15 to 10080");

  if (errors.length > 0 || !company || !lists) return { number, raw, errors };

  const start = raw.start_date;
  const [, month, day] = start.split("-").map(Number);
  const draft: Draft = {
    ...emptyDraft(company, start),
    title: raw.title,
    titleEdited: raw.title !== "",
    category: raw.category,
    description: raw.description,
    locationIds,
    checklistIds,
    userIds,
    assigneeMode: mode as Draft["assigneeMode"],
    kind,
    interval: interval!,
    weekdays: weekdays.length > 0 ? weekdays.sort((a, b) => a - b) : [weekdayOf(start)],
    monthMode: "day",
    monthDay: monthDay ?? day!,
    month: month!,
    end: kind !== "once" && raw.end_date !== "" ? "until" : "never",
    until: raw.end_date,
    startTime: raw.start_time,
    durationMinutes: duration!,
  };
  return { number, raw, errors, body: toBody(draft, resolvePicks(draft, lists)) };
}
