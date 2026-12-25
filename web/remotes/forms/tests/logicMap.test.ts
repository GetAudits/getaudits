import { describe, expect, it } from "vitest";
import { logicMap } from "../src/builder/logicMapModel";
import type { Content } from "../src/builder/model";

const yesNo = [{ id: "yes", label: "Yes" }, { id: "no", label: "No" }];
const content = (...questions: object[]) => ({ pages: [{ id: "p", title: "P", sections: [{ id: "s", title: "S", questions, subsections: [] }] }] }) as unknown as Content;
const choice = (id: string, condition: object | null = null, over: object = {}) => ({ id, type: "single-choice", text: id, options: yesNo, condition, ...over });

describe("question logic (FR-028-08)", () => {
  it("places each question one step after the one it waits for, and leaves out the rest", () => {
    const map = logicMap(content(choice("a"), choice("b", { questionId: "a", anyOf: ["no"] }), choice("c", { questionId: "b", anyOf: ["yes"] }), choice("d")));
    expect(map.columns.map((c) => c.nodes.map((n) => n.id))).toEqual([["a"], ["b"], ["c"]]);
    expect(map.links).toEqual([{ from: "a", to: "b", dashed: false }, { from: "b", to: "c", dashed: false }]);
    expect(map.alone).toBe(1);
    expect(map.problems.size).toBe(0);
    expect(map.sentences[1]).toBe('Question 2, b: shows when "a" is No.');
  });

  it.each([
    ["an answer that was removed", [choice("a"), choice("b", { questionId: "a", anyOf: ["partly"] })], /answer that was removed/],
    ["a question that was removed", [choice("b", { questionId: "gone", anyOf: ["yes"] })], /question that was removed/],
    ["a later question", [choice("b", { questionId: "z", anyOf: ["yes"] }), choice("z")], /comes after it/],
    ["a question turned off", [choice("a", null, { enabled: false }), choice("b", { questionId: "a", anyOf: ["yes"] })], /turned off/],
    ["a number out of reach", [{ id: "a", type: "slider", text: "a", min: 0, max: 10 }, choice("b", { questionId: "a", compare: { op: "gt", value: 10 } })], /highest answer is 10/],
  ])("says why a question can never show: %s", (_, questions, reason) => {
    expect(logicMap(content(...questions)).problems.get("b")).toMatch(reason);
  });

  it("draws a line to the later question it waits for, and never a loop", () => {
    expect(logicMap(content(choice("b", { questionId: "z", anyOf: ["yes"] }), choice("z"))).links).toEqual([{ from: "z", to: "b", dashed: true }]);
    expect(logicMap(content(choice("a", { questionId: "a", anyOf: ["yes"] }))).links).toEqual([]);
    expect(logicMap(content(choice("a", { questionId: "b", anyOf: ["yes"] }), choice("b", { questionId: "a", anyOf: ["yes"] }))).links).toHaveLength(1);
  });

  it("carries the problem on to the questions that wait for it", () => {
    const map = logicMap(content(choice("a"), choice("b", { questionId: "a", anyOf: ["gone"] }), choice("c", { questionId: "b", anyOf: ["yes"] })));
    expect(map.problems.get("c")).toBe('It waits for "b", which can never show.');
    expect(map.columns[2]!.nodes[0]!.tone).toBe("problem");
  });

  it("is quick for a checklist of 1,000 questions", () => {
    const start = performance.now();
    logicMap(content(choice("q0"), ...Array.from({ length: 999 }, (_, i) => choice(`q${i + 1}`, { questionId: `q${i - (i % 7)}`, anyOf: ["yes"] }))));
    expect(performance.now() - start).toBeLessThan(1500);
  });
});
