import { describe, expect, it } from "vitest";
import { tagLabel } from "../src/wizard/wizardApi";
import {
  emptyDraft,
  fromSchedule,
  resolvePicks,
  stepErrors,
  toBody,
  toRule,
  weekdayOf,
  windowEnd,
  type Lists,
} from "../src/wizard/wizardModel";
import { schedule } from "./fakeSchedules";

const id = (n: number) => n.toString(16).padStart(32, "0");
const CO = id(1);
const LISTS: Lists = {
  locations: [
    { id: id(10), name: "North", code: "N1", timeZone: "Europe/London", companyId: CO, tags: ["Region: North"] },
    { id: id(11), name: "South", code: "S1", timeZone: "Asia/Kolkata", companyId: CO, tags: [] },
  ],
  people: [
    { id: id(20), name: "Ana", email: "ana@example.test", tags: ["Team: Leads"] },
    { id: id(21), name: "Ben", email: null, tags: [] },
  ],
  checklists: [
    { id: id(30), name: "Fire", departmentIds: [id(40)], tagIds: [] },
    { id: id(31), name: "Food", departmentIds: [], tagIds: [] },
  ],
  locationTags: [{ id: id(50), label: "Region: North" }],
  userTags: [{ id: id(51), label: "Team: Leads" }],
};
const TODAY = "2027-01-06";

describe("wizard model", () => {
  it("counts weekdays from Monday as 0", () => {
    expect(weekdayOf("2027-01-04")).toBe(0);
    expect(weekdayOf("2027-01-10")).toBe(6);
  });

  it("starts weekly on today's weekday at 09:00 for one hour", () => {
    const d = emptyDraft({ id: CO, name: "Company A" }, TODAY);
    expect(d.weekdays).toEqual([2]);
    expect(toRule(d)).toEqual({ kind: "weekly", interval: 1, start: TODAY, end: "never", weekdays: [2] });
    expect(d.dueSoonMinutes).toBe(1440);
    expect(d.lateMinutes).toBe(0);
  });

  it("resolves tags and departments to exact lists", () => {
    const d = {
      ...emptyDraft({ id: CO, name: "Company A" }, TODAY),
      locationTagIds: [id(50)],
      departmentIds: [id(40)],
      userTagIds: [id(51)],
      userIds: [id(21)],
    };
    const r = resolvePicks(d, LISTS);
    expect(r.locations?.map((l) => l.name)).toEqual(["North"]);
    expect(r.locations?.[0]).toEqual({ id: id(10), name: "North", timeZone: "Europe/London", companyId: CO });
    expect(r.checklists?.map((c) => c.name)).toEqual(["Fire"]);
    expect(r.assignees?.map((p) => p.name)).toEqual(["Ana", "Ben"]);
    expect(r.assigneesByLocation).toBeUndefined();
  });

  it("keeps only chosen people per location with responsible only", () => {
    const d = {
      ...emptyDraft({ id: CO, name: "Company A" }, TODAY),
      locationIds: [id(10), id(11)],
      checklistIds: [id(31)],
      userIds: [id(20)],
      responsibleOnly: true,
    };
    const r = resolvePicks(d, LISTS, { [id(10)]: [id(20), id(21)] });
    expect(r.assigneesByLocation).toEqual({ [id(10)]: [id(20)], [id(11)]: [] });
  });

  it("builds monthly, yearly and ending rules", () => {
    const base = emptyDraft({ id: CO, name: "Company A" }, TODAY);
    expect(toRule({ ...base, kind: "monthly", monthMode: "nth", nth: -1, weekday: 4, end: "count", count: 3 })).toEqual(
      { kind: "monthly", interval: 1, start: TODAY, end: "count", nth: -1, weekday: 4, count: 3 },
    );
    expect(toRule({ ...base, kind: "yearly", month: 3, monthDay: 31, end: "until", until: "2030-01-01" })).toEqual({
      kind: "yearly",
      interval: 1,
      start: TODAY,
      end: "until",
      month: 3,
      monthDay: 31,
      until: "2030-01-01",
    });
    expect(toRule({ ...base, kind: "once", end: "count" })).toEqual({ kind: "once", interval: 1, start: TODAY, end: "never" });
  });

  it("shows a window ending on a later day", () => {
    expect(windowEnd("09:00", 60)).toBe("10:00");
    expect(windowEnd("22:00", 180)).toBe("01:00 (+1d)");
  });

  it("sends the suggested title as empty and the picks with the resolved lists", () => {
    const d = { ...emptyDraft({ id: CO, name: "Company A" }, TODAY), locationIds: [id(11)], checklistIds: [id(31)] };
    const body = toBody(d, resolvePicks(d, LISTS));
    expect(body.title).toBe("");
    expect(body.locationPicks).toEqual({ tagIds: [], locationIds: [id(11)] });
    expect(body.resolved.locations?.map((l) => l.timeZone)).toEqual(["Asia/Kolkata"]);
    expect(toBody({ ...d, title: "  Night walk ", titleEdited: true }, body.resolved).title).toBe("Night walk");
  });

  it("names what each step is missing", () => {
    const d = emptyDraft({ id: CO, name: "Company A" }, TODAY);
    expect(stepErrors(0, d, resolvePicks(d, LISTS))).toEqual({
      locations: "Choose at least one location",
      checklists: "Choose at least one checklist",
      assignees: "Choose at least one assignee",
    });
    const bad = { ...d, weekdays: [], interval: 0, startTime: "9am", durationMinutes: 5, end: "until" as const };
    expect(Object.keys(stepErrors(1, bad, {}))).toEqual(["interval", "weekdays", "until", "startTime", "duration"]);
  });

  it("prefills edit and clone from a saved schedule", () => {
    const saved = schedule(1, { rule: { kind: "weekly", interval: 2, start: "2027-01-04", weekdays: [0, 3], end: "never" } });
    const edit = fromSchedule(saved, "edit", TODAY);
    expect(edit.start).toBe("2027-01-04");
    expect(edit.weekdays).toEqual([0, 3]);
    expect(edit.interval).toBe(2);
    expect(edit.title).toBe("Schedule 1");
    expect(fromSchedule(saved, "clone", TODAY).start).toBe(TODAY);
  });

  it("labels uncategorised tags by name alone", () => {
    expect(tagLabel("Uncategorised", "demo")).toBe("demo");
    expect(tagLabel("Region", "North")).toBe("Region: North");
  });
});
