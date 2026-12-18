import { describe, expect, it } from "vitest";
import budgets from "../../../budgets.json";

describe("budgets", () => {
  it("holds the three gzip budgets from plan A4", () => {
    expect(budgets.host).toBe(180);
    expect(budgets.remote).toBe(50);
    expect(budgets.firstLoad).toBe(220);
  });
});
