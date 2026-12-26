import { describe, expect, it } from "vitest";
import { readAddresses, readCsv } from "../src/invite/addresses";

// 033 T5: reading pasted addresses and CSV files (FR-033-05).
describe("addresses", () => {
  it("reads one a line, or between commas and semicolons, with or without names", () => {
    const { people, wrong } = readAddresses("Ines Sousa <Ines@Example.test>\nkarl@example.test; tomas@example.test, ines@example.test\nnobody");
    expect(people).toEqual([
      { email: "ines@example.test", firstName: "Ines", lastName: "Sousa" },
      { email: "karl@example.test", firstName: "", lastName: "" },
      { email: "tomas@example.test", firstName: "", lastName: "" },
    ]);
    expect(wrong).toEqual(["nobody"]);
  });

  it("finds the columns of a CSV file by their headings, in any order", () => {
    const csv = '\uFEFFLast name,First name,E-mail\r\n"Sousa, Dr",Ines,ines@example.test\r\n,,karl@example.test\r\n';
    expect(readCsv(csv).split("\n")).toEqual(["Ines Sousa  Dr <ines@example.test>", "karl@example.test"]);
    expect(readAddresses(readCsv(csv)).people[0]).toEqual({ email: "ines@example.test", firstName: "Ines", lastName: "Sousa Dr" });
  });

  it("reads a list with no headings, and semicolons", () => {
    expect(readCsv("ines@example.test;Ines\nkarl@example.test;Karl")).toBe("ines@example.test\nkarl@example.test");
    expect(readCsv("")).toBe("");
  });
});
