import { describe, expect, it } from "vitest";
import { activeCount, addDays, apiQuery, defaultFilters, readFilters, writeFilters } from "../src/filters/filters";

// 007 T17 (FR-007-01, 02): filters live in the page address under the service's names.

const TODAY = "2027-01-06";

describe("filters in the address", () => {
  it("defaults to the last 30 days with nothing chosen", () => {
    expect(readFilters(new URLSearchParams(), TODAY)).toEqual(defaultFilters(TODAY));
    expect(defaultFilters(TODAY).from).toBe("2026-12-08");
    expect(addDays("2027-03-01", -1)).toBe("2027-02-28");
  });

  it("reads lists, dates and failed only, ignoring repeats", () => {
    const f = readFilters(new URLSearchParams("from=2026-12-01&to=2026-12-31&company=a&company=a&company=b&field=x:East&failedOnly=true"), TODAY);
    expect(f).toMatchObject({ from: "2026-12-01", to: "2026-12-31", company: ["a", "b"], field: ["x:East"], failedOnly: true });
  });

  it("a lone end date counts 30 days back from it", () => {
    expect(readFilters(new URLSearchParams("to=2026-11-30"), TODAY).from).toBe("2026-11-01");
  });

  it("writes only what differs from the defaults and keeps other parameters", () => {
    const params = new URLSearchParams("groupBy=checklist&company=old");
    const out = writeFilters(params, { ...defaultFilters(TODAY), checklist: ["k1"], failedOnly: true }, TODAY);
    expect(out.toString()).toBe("groupBy=checklist&checklist=k1&failedOnly=true");
    const dated = writeFilters(new URLSearchParams(), { ...defaultFilters(TODAY), from: "2026-12-10" }, TODAY);
    expect(dated.toString()).toBe("from=2026-12-10&to=2027-01-06");
  });

  it("sends the service only the filter parameters, plus extras", () => {
    const params = new URLSearchParams("groupBy=checklist&location=l1&failedOnly=true&tab=x");
    expect(apiQuery(params, { groupBy: "location", page: undefined })).toBe("?failedOnly=true&location=l1&groupBy=location");
    expect(apiQuery(new URLSearchParams())).toBe("");
  });

  it("counts active filters", () => {
    expect(activeCount(new URLSearchParams("from=2026-12-01&to=2026-12-31&company=a&company=b&failedOnly=true"))).toBe(3);
    expect(activeCount(new URLSearchParams("groupBy=location"))).toBe(0);
  });
});
