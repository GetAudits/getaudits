import { afterEach, describe, expect, it, vi } from "vitest";
import { downloadCsv, toCsv } from "../src/access/csv";

describe("CSV", () => {
  afterEach(() => vi.restoreAllMocks());

  it("quotes commas, quotes and new lines, and guards against formulas", () => {
    const text = toCsv(
      ["Name", "Note"],
      [
        ["Plain", "a,b"],
        ['Say "hi"', "line\nbreak"],
        ["=SUM(A1)", "+1"],
      ],
    );
    expect(text).toBe(
      'Name,Note\r\nPlain,"a,b"\r\n"Say ""hi""","line\nbreak"\r\n\'=SUM(A1),\'+1\r\n',
    );
  });

  it("keeps a formula hidden behind spaces as text", () => {
    expect(toCsv(["A"], [[" =1+1"], ["\n@x"], ["a =b"]])).toBe('A\r\n\' =1+1\r\n"\'\n@x"\r\na =b\r\n');
  });

  it("downloads a file with the given name", () => {
    const createUrl = vi.fn(() => "blob:test");
    const revokeUrl = vi.fn();
    Object.assign(URL, { createObjectURL: createUrl, revokeObjectURL: revokeUrl });
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    downloadCsv("access.csv", ["A"], [["1"]]);
    expect(createUrl).toHaveBeenCalledOnce();
    expect(click).toHaveBeenCalledOnce();
    expect(revokeUrl).toHaveBeenCalledWith("blob:test");
  });
});
