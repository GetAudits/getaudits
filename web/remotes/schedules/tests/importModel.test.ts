import { describe, expect, it } from "vitest";
import { buildRow, COLUMNS, companiesIn, MAX_ROWS, parseCsv, readRows, templateCsv, type ImportContext } from "../src/import/importModel";
import type { Lists } from "../src/wizard/wizardModel";

const id = (n: number) => n.toString(16).padStart(32, "0");
const CO = id(1);
const LISTS: Lists = {
  locations: [
    { id: id(10), name: "North", code: "N1", timeZone: "Europe/London", companyId: CO, tags: [] },
    { id: id(11), name: "South", code: "S1", timeZone: "Asia/Kolkata", companyId: CO, tags: [] },
  ],
  people: [
    { id: id(20), name: "Ana", email: "ana@example.test", tags: [] },
    { id: id(21), name: "Ben", email: null, tags: [] },
  ],
  checklists: [
    { id: id(30), name: "Fire Safety", departmentIds: [], tagIds: [] },
    { id: id(31), name: "Food Hygiene", departmentIds: [], tagIds: [] },
    { id: id(32), name: "Twice", departmentIds: [], tagIds: [] },
    { id: id(33), name: "twice", departmentIds: [], tagIds: [] },
  ],
  locationTags: [],
  userTags: [],
};
const CTX: ImportContext = { companies: [{ id: CO, name: "Company A", code: "CA" }], lists: { [CO]: LISTS } };

const HEADER = COLUMNS.join(",");
function csv(...rows: Record<string, string>[]): string {
  const line = (r: Record<string, string>) => COLUMNS.map((c) => r[c] ?? "").join(",");
  return [HEADER, ...rows.map(line)].join("\r\n");
}
const GOOD = {
  title: "Weekly fire check",
  company_code: "ca",
  location_codes: "N1; s1",
  checklist_names: "fire safety",
  assignee_emails: "ANA@example.test",
  frequency: "weekly",
  weekdays: "Mon;Wednesday",
  start_date: "2027-01-04",
  end_date: "2027-03-01",
  start_time: "09:30",
  duration_minutes: "90",
};

function one(row: Record<string, string>) {
  const read = readRows(csv(row));
  if ("error" in read) throw new Error(read.error);
  return buildRow(read.rows[0]!, 1, CTX);
}

describe("parseCsv", () => {
  it("handles quotes, commas, doubled quotes, line breaks in quotes and a byte order mark", () => {
    const text = '\uFEFFa,b,c\r\n"x, y","say ""hi""","two\nlines"\n\n';
    expect(parseCsv(text)).toEqual([
      ["a", "b", "c"],
      ["x, y", 'say "hi"', "two\nlines"],
    ]);
  });
});

describe("readRows", () => {
  it("reads the template back as one row with every column", () => {
    const read = readRows(templateCsv());
    expect("rows" in read && read.rows).toHaveLength(1);
  });

  it("refuses missing and unknown columns, an empty file and too many rows", () => {
    expect(readRows("title,company_code\nA,B")).toEqual({ error: expect.stringContaining("Missing columns: category, description") });
    expect(readRows(`${HEADER},colour\n`)).toEqual({ error: "Unknown columns: colour" });
    expect(readRows(HEADER)).toEqual({ error: "The file has no rows to import" });
    const many = [HEADER, ...Array.from({ length: MAX_ROWS + 1 }, () => "x")].join("\n");
    expect(readRows(many)).toEqual({ error: `The file has ${MAX_ROWS + 1} rows; import at most ${MAX_ROWS} at a time` });
  });
});

describe("buildRow", () => {
  it("turns a good row into the schedule the wizard would save", () => {
    const row = one(GOOD);
    expect(row.errors).toEqual([]);
    expect(row.body).toMatchObject({
      companyId: CO,
      companyName: "Company A",
      title: "Weekly fire check",
      assigneeMode: "any",
      locationPicks: { locationIds: [id(10), id(11)], tagIds: [] },
      checklistPicks: { checklistIds: [id(30)], departmentIds: [] },
      assigneePicks: { userIds: [id(20)], tagIds: [] },
      rule: { kind: "weekly", interval: 1, start: "2027-01-04", weekdays: [0, 2], end: "until", until: "2027-03-01" },
      startTime: "09:30",
      durationMinutes: 90,
    });
    expect((row.body!.resolved.locations ?? []).map((l) => l.name)).toEqual(["North", "South"]);
    expect(row.body!.resolved.assignees).toEqual([{ id: id(20), name: "Ana" }]);
  });

  it("fills a monthly and a yearly rule from the start date", () => {
    expect(one({ ...GOOD, frequency: "monthly", weekdays: "", end_date: "" }).body!.rule).toEqual({
      kind: "monthly", interval: 1, start: "2027-01-04", monthDay: 4, end: "never",
    });
    expect(one({ ...GOOD, frequency: "yearly", weekdays: "", end_date: "", interval: "2" }).body!.rule).toEqual({
      kind: "yearly", interval: 2, start: "2027-01-04", month: 1, monthDay: 4, end: "never",
    });
    expect(one({ ...GOOD, frequency: "once", weekdays: "", end_date: "" }).body!.rule).toEqual({
      kind: "once", interval: 1, start: "2027-01-04", end: "never",
    });
  });

  it("lists every problem in a bad row", () => {
    const row = one({
      ...GOOD,
      company_code: "",
      location_codes: "N1;X9",
      checklist_names: "Twice;Nope",
      assignee_emails: "who@example.test",
      mode: "both",
      frequency: "hourly",
      interval: "0",
      start_date: "2027-02-30",
      start_time: "25:00",
      duration_minutes: "10",
    });
    expect(row.body).toBeUndefined();
    expect(row.errors).toEqual([
      "company_code is required",
      "mode must be any or each",
      "frequency must be once, daily, weekly, monthly or yearly",
      "interval must be a whole number from 1 to 99",
      "start_date must be a real date as YYYY-MM-DD",
      "start_time must be HH:MM, 00:00 to 23:59",
      "duration_minutes must be a whole number from 15 to 10080",
    ]);
    const lookups = one({ ...GOOD, location_codes: "N1;X9", checklist_names: "Twice;Nope", assignee_emails: "who@example.test" });
    expect(lookups.errors).toEqual([
      "location code X9 is not an active location you can schedule in Company A",
      "checklist name Twice matches more than one published checklist",
      "checklist Nope is not published",
      "who@example.test is not a person you can assign",
    ]);
  });

  it("checks weekdays, month day, end date and company", () => {
    expect(one({ ...GOOD, weekdays: "Funday" }).errors).toEqual(["weekdays: Funday is not a day of the week"]);
    expect(one({ ...GOOD, frequency: "monthly", weekdays: "", month_day: "32" }).errors).toEqual([
      "month_day must be a whole number from 1 to 31",
    ]);
    expect(one({ ...GOOD, end_date: "2026-12-31" }).errors).toEqual(["end_date must be on or after start_date"]);
    expect(one({ ...GOOD, company_code: "ZZ" }).errors).toEqual(["company code ZZ is not one of your companies"]);
    expect(one({ ...GOOD, location_codes: "", checklist_names: "" }).errors).toEqual([
      "location_codes needs at least one location code",
      "checklist_names needs at least one checklist",
    ]);
  });

  it("lists the companies a file uses, once each", () => {
    const read = readRows(csv(GOOD, { ...GOOD, company_code: "CA" }, { ...GOOD, company_code: "ZZ" }));
    expect("rows" in read && companiesIn(read.rows, CTX.companies)).toEqual([CTX.companies[0]]);
  });
});
