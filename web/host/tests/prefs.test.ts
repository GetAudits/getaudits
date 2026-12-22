// 014 T5 and T14 (FR-014-11): device preferences, kept per user, nothing but the user id as key.
import { beforeEach, describe, expect, it } from "vitest";
import { readPrefs, writePrefs } from "../src/session/prefs";

beforeEach(() => localStorage.clear());

describe("prefs", () => {
  it("are empty for a new user and remember what is written, per user", () => {
    expect(readPrefs("u1")).toEqual({});
    writePrefs("u1", { menuCollapsed: true });
    expect(readPrefs("u1")).toEqual({ menuCollapsed: true });
    expect(readPrefs("u2")).toEqual({});
    expect(localStorage.getItem("ga:prefs:u1")).toBe('{"menuCollapsed":true}');
  });

  it("merge a change into what is stored", () => {
    writePrefs("u1", { menuCollapsed: true });
    writePrefs("u1", { menuCollapsed: false });
    expect(readPrefs("u1")).toEqual({ menuCollapsed: false });
  });

  it("ignore stored values that are not ours", () => {
    localStorage.setItem("ga:prefs:u1", "not json");
    expect(readPrefs("u1")).toEqual({});
    localStorage.setItem("ga:prefs:u1", '{"menuCollapsed":"yes","other":1}');
    expect(readPrefs("u1")).toEqual({});
  });
});
