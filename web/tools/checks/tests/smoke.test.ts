import { describe, expect, it } from "vitest";
import budgets from "../../../budgets.json";

describe("budgets", () => {
  // Host 184 KB since 014 T10 (014 plan A3, recorded decision); fonts measured as served.
  it("holds the gzip budgets from plan A4 and the fonts budget of 014", () => {
    expect(budgets.host).toBe(184);
    expect(budgets.remote).toBe(50);
    expect(budgets.firstLoad).toBe(220);
    expect(budgets.fonts).toBe(110);
  });
});
