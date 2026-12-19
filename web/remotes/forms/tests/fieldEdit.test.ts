import { describe, expect, it } from "vitest";
import {
  applyPreset,
  finishEditing,
  fromFavourite,
  newQuestion,
  startEditing,
  toFavouriteSettings,
  type Editing,
} from "../src/builder/fields/edit";
import type { Question } from "../src/builder/model";
import FIELD_TYPES from "./fieldTypes.json";

const defaults = (code: string) => FIELD_TYPES.types.find((t) => t.code === code)!.defaults as Record<string, unknown>;
const preset = (name: string) => FIELD_TYPES.presets.find((p) => p.name === name)!;

function editing(code: string, change: (e: Editing) => void = () => {}): Editing {
  const e = startEditing(newQuestion(code, defaults(code)));
  e.q.text = "A question";
  change(e);
  return e;
}

const errorsOf = (e: Editing, scoring = true) => {
  const out = finishEditing(e, scoring);
  return "errors" in out ? Object.values(out.errors) : [];
};

describe("newQuestion", () => {
  it("starts from the service defaults with a new id", () => {
    const q = newQuestion("slider", defaults("slider"));
    expect(q).toMatchObject({ type: "slider", text: "", min: 0, max: 100, step: 1 });
    expect(q.id).toMatch(/^[0-9a-f]{32}$/);
  });
});

describe("finishEditing", () => {
  it("needs the question text", () => {
    expect(errorsOf(editing("text", (e) => (e.q.text = "  ")))).toEqual(["Enter the question."]);
  });

  it("checks links: a label and an https address, at most five", () => {
    const e = editing("email", (x) => {
      x.q.links = [
        { label: "", url: "https://example.com/a" },
        { label: "Guide", url: "http://example.com" },
      ];
    });
    expect(errorsOf(e)).toEqual(["Enter a label for link 1.", "Link 2 must start with https://."]);
  });

  it("reads numbers and checks number ranges", () => {
    const e = editing("number", (x) => {
      x.nums.min = "10";
      x.nums.max = "5";
    });
    expect(errorsOf(e)).toEqual(["Minimum must not be more than maximum."]);
    const ok = finishEditing(editing("number", (x) => {
      x.nums.min = "0";
      x.nums.max = "10";
      x.nums.default = "";
    }), true);
    expect("question" in ok && ok.question).toMatchObject({ min: 0, max: 10, default: null });
    expect(errorsOf(editing("number", (x) => (x.nums.max = "ten")))).toEqual(["Maximum must be a number."]);
  });

  it("checks slider ranges and steps", () => {
    expect(errorsOf(editing("slider", (x) => ((x.nums.min = "5"), (x.nums.max = "5"))))).toEqual(["Minimum must be less than maximum."]);
    expect(errorsOf(editing("slider", (x) => (x.nums.step = "0")))).toEqual(["Step must be more than 0."]);
    expect(errorsOf(editing("slider", (x) => (x.nums.default = "200")))).toEqual(["Default value must be between the minimum and maximum."]);
  });

  it("checks text length and phone country codes", () => {
    expect(errorsOf(editing("text", (x) => (x.nums.maxLength = "0")))).toEqual(["Maximum length must be a whole number from 1 to 10000."]);
    expect(errorsOf(editing("phone", (x) => (x.q = { ...x.q, countryCode: "44" } as Question)))).toEqual(["Country code must look like +44."]);
  });

  it("checks multiple-choice selection limits against the answers", () => {
    const e = editing("multiple-choice", (x) => {
      applyPreset(x, preset("Yes / No / N/A"));
      x.nums.minSelections = "2";
      x.nums.maxSelections = "1";
    });
    expect(errorsOf(e)).toEqual(["Minimum selections must not be more than maximum selections."]);
    const tooMany = editing("multiple-choice", (x) => {
      applyPreset(x, preset("Yes / No / N/A"));
      x.nums.maxSelections = "4";
    });
    expect(errorsOf(tooMany)).toEqual(["Maximum selections must not be more than the number of answers."]);
  });

  it("checks rating labels against the scale", () => {
    const e = editing("rating", (x) => (x.q = { ...x.q, scale: 3, labels: ["a", "b", "c", "d"] } as Question));
    expect(errorsOf(e)).toEqual(["Give at most 3 labels."]);
  });

  it("fills answers from a preset with new ids, and scores only when scoring is on", () => {
    const e = editing("single-choice", (x) => applyPreset(x, preset("Yes / No / N/A")));
    const out = finishEditing(e, true);
    expect("question" in out).toBe(true);
    const q = (out as { question: Question & { options: { id: string; label: string; score: number | null; na: boolean; failed: boolean }[] } }).question;
    expect(q.options.map((o) => [o.label, o.score, o.na, o.failed])).toEqual([
      ["Yes", 1, false, false],
      ["No", 0, false, true],
      ["N/A", null, true, false],
    ]);
    expect(new Set(q.options.map((o) => o.id)).size).toBe(3);
    e.scores[q.options[0]!.id] = "150";
    expect(errorsOf(e)).toEqual(["Score for answer 1 must be from 0 to 100."]);
    expect(errorsOf(e, false)).toEqual([]);
    const unscored = finishEditing(e, false) as { question: { options: { score: number | null }[] } };
    expect(unscored.question.options.map((o) => o.score)).toEqual([null, null, null]);
  });
});

describe("conditions", () => {
  it("needs at least one answer, or a number to compare with", () => {
    const src = "a".repeat(32);
    expect(errorsOf(editing("text", (x) => (x.q.condition = { questionId: src, anyOf: [] })))).toEqual([
      "Choose at least one answer for the condition.",
    ]);
    const compare = editing("text", (x) => {
      x.q.condition = { questionId: src, compare: { op: "gt", value: 0 } };
      x.nums.compareValue = "";
    });
    expect(errorsOf(compare)).toEqual(["Enter a number to compare with."]);
    compare.nums.compareValue = "8.5";
    const out = finishEditing(compare, true) as { question: Question };
    expect(out.question.condition).toEqual({ questionId: src, compare: { op: "gt", value: 8.5 } });
  });

  it("keeps no condition as null", () => {
    const out = finishEditing(editing("text"), true) as { question: Question };
    expect(out.question.condition).toBeNull();
  });
});

describe("favourites", () => {
  it("stores a question without its id and condition, and makes a new question from it with new ids", () => {
    const e = editing("dropdown", (x) => applyPreset(x, preset("1 to 5")));
    const q = (finishEditing(e, true) as { question: Question }).question;
    const settings = toFavouriteSettings({ ...q, condition: { questionId: "a".repeat(32) } } as Question);
    expect(settings).not.toHaveProperty("id");
    expect(settings).not.toHaveProperty("condition");
    const again = fromFavourite({ id: "f".repeat(32), name: "Site safety", fieldType: "dropdown", settings, updatedAt: "" });
    expect(again.type).toBe("dropdown");
    expect(again.text).toBe("A question");
    expect(again.id).not.toBe(q.id);
    const ids = (again as { options: { id: string }[] }).options.map((o) => o.id);
    expect(ids).toHaveLength(5);
    expect(ids.some((id) => (q as { options: { id: string }[] }).options.some((o) => o.id === id))).toBe(false);
  });
});
