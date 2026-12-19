import { describe, expect, it } from "vitest";
import {
  addPage,
  addSection,
  addSubsection,
  brokenConditions,
  containerOf,
  countQuestions,
  dependentsOf,
  duplicateQuestion,
  filterQuestions,
  moveContainer,
  movePage,
  moveQuestion,
  newId,
  removeContainer,
  removePage,
  removeQuestions,
  replaceQuestion,
  setRequired,
  updateContainer,
  updatePage,
  type Content,
  type Question,
} from "../src/builder/model";

const id = (n: number) => n.toString(16).padStart(32, "0");

function q(n: number, over: Partial<Question> = {}): Question {
  return { id: id(n), type: "text", text: `Q${n}`, help: "", required: false, ...over } as Question;
}

function sample(): Content {
  return {
    scoring: true,
    pages: [
      {
        id: id(1),
        title: "Page 1",
        sections: [
          {
            id: id(10),
            title: "Kitchen",
            help: "",
            questions: [
              q(100, {
                type: "single-choice",
                text: "Clean?",
                options: [
                  { id: id(901), label: "Yes", colour: "green", score: 1, failed: false, na: false },
                  { id: id(902), label: "No", colour: "red", score: 0, failed: true, na: false },
                ],
              } as Partial<Question>),
              q(101, { condition: { questionId: id(100), anyOf: [id(902)] } } as Partial<Question>),
            ],
            subsections: [{ id: id(11), title: "Fridge", help: "", questions: [q(102, { required: true })] }],
          },
          { id: id(20), title: "Pool", help: "", questions: [q(200)], subsections: [] },
        ],
      },
      { id: id(2), title: "Page 2", sections: [{ id: id(30), title: "Roof", help: "", questions: [], subsections: [] }] },
    ],
  };
}

const order = (c: Content) =>
  c.pages.flatMap((p) => p.sections!.flatMap((s) => [...s.questions!, ...s.subsections!.flatMap((x) => x.questions!)])).map((x) => x.text);

describe("ids", () => {
  it("makes 32-character lowercase hex ids, all different", () => {
    const a = newId();
    expect(a).toMatch(/^[0-9a-f]{32}$/);
    expect(newId()).not.toBe(a);
  });
});

describe("pages", () => {
  it("adds a page with one section, renames and moves pages", () => {
    let c = addPage(sample());
    expect(c.pages).toHaveLength(3);
    expect(c.pages[2]!.title).toBe("Page 3");
    expect(c.pages[2]!.sections).toHaveLength(1);
    c = updatePage(c, c.pages[2]!.id, { title: "Outside" });
    expect(c.pages[2]!.title).toBe("Outside");
    const moved = movePage(c, 2, 0);
    expect("content" in moved && moved.content.pages[0]!.title).toBe("Outside");
  });

  it("keeps at least one page", () => {
    const one: Content = { scoring: true, pages: [sample().pages[1]!] };
    expect(() => removePage(one, id(2))).toThrow("A checklist needs at least one page.");
    expect(removePage(sample(), id(2)).pages).toHaveLength(1);
  });

  it("refuses a page move that puts a question before the one it depends on", () => {
    const c = sample();
    c.pages[1]!.sections![0]!.questions = [q(300, { condition: { questionId: id(200), compare: { op: "eq", value: 1 } } } as Partial<Question>)];
    const result = movePage(c, 1, 0);
    expect(result).toEqual({ error: 'Not moved: "Q300" depends on an earlier question, "Q200".' });
  });
});

describe("sections and sub-sections", () => {
  it("adds, edits, moves and removes sections and one level of sub-sections", () => {
    let c = addSection(sample(), id(2));
    expect(c.pages[1]!.sections!.map((s) => s.title)).toEqual(["Roof", "Section 2"]);
    c = addSubsection(c, id(20));
    expect(c.pages[0]!.sections![1]!.subsections![0]!.title).toBe("Sub-section 1");
    c = updateContainer(c, id(11), { title: "Cold store", help: "Check daily" });
    expect(containerOf(c, id(11))?.container.title).toBe("Cold store");
    const moved = moveContainer(c, id(1), 1, 0);
    expect("content" in moved && moved.content.pages[0]!.sections![0]!.title).toBe("Pool");
    c = removeContainer(c, id(11));
    expect(c.pages[0]!.sections![0]!.subsections).toHaveLength(0);
    expect(order(c)).not.toContain("Q102");
  });

  it("refuses a sub-section inside a sub-section", () => {
    expect(() => addSubsection(sample(), id(11))).toThrow("Sub-sections go one level deep.");
  });

  it("counts questions per page, including sub-sections", () => {
    expect(countQuestions(sample().pages[0]!)).toBe(4);
  });
});

describe("questions", () => {
  it("moves within and between sections", () => {
    const within = moveQuestion(sample(), id(102), id(11), 0);
    expect("content" in within).toBe(true);
    const between = moveQuestion(sample(), id(200), id(10), 0);
    expect("content" in between && order(between.content)).toEqual(["Q200", "Clean?", "Q101", "Q102"]);
  });

  it("refuses to move a question after one that depends on it and names the dependent (AC-003-05)", () => {
    const result = moveQuestion(sample(), id(100), id(20), 1);
    expect(result).toEqual({ error: 'Not moved: "Q101" depends on an earlier question, "Clean?".' });
  });

  it("duplicates a question right after it with new ids for it and its options", () => {
    const c = duplicateQuestion(sample(), id(100));
    const qs = c.pages[0]!.sections![0]!.questions!;
    expect(qs.map((x) => x.text)).toEqual(["Clean?", "Clean?", "Q101"]);
    expect(qs[1]!.id).not.toBe(id(100));
    const opts = (qs[1] as { options: { id: string }[] }).options.map((o) => o.id);
    expect(opts).not.toContain(id(901));
    expect(new Set(opts).size).toBe(2);
  });

  it("lists dependents and clears their conditions when removing", () => {
    expect(dependentsOf(sample(), [id(100)]).map((x) => x.text)).toEqual(["Q101"]);
    const c = removeQuestions(sample(), [id(100)]);
    expect(order(c)).toEqual(["Q101", "Q102", "Q200"]);
    expect(c.pages[0]!.sections![0]!.questions![0]!.condition).toBeNull();
    // Removing the section removes Q101 too, so nothing outside it depends on Q100.
    expect(dependentsOf(sample(), [id(10)])).toEqual([]);
  });

  it("drops removed answers from conditions when a question is edited, clearing empty ones", () => {
    const c = sample();
    const source = c.pages[0]!.sections![0]!.questions![0]! as Question & { options: { id: string }[] };
    const keepYes = replaceQuestion(c, { ...source, options: [source.options[0]!] } as Question);
    expect(keepYes.pages[0]!.sections![0]!.questions![1]!.condition).toBeNull();
    const both = replaceQuestion(c, { ...source, text: "Clean now?" } as Question);
    expect(both.pages[0]!.sections![0]!.questions![1]!.condition).toEqual({ questionId: id(100), anyOf: [id(902)] });
    expect(both.pages[0]!.sections![0]!.questions![0]!.text).toBe("Clean now?");
  });

  it("sets mandatory on several questions", () => {
    const c = setRequired(sample(), [id(101), id(200)], true);
    expect(order(c)).toHaveLength(4);
    expect(c.pages[0]!.sections![1]!.questions![0]!.required).toBe(true);
  });

  it("finds broken conditions, and leaves pre-existing ones from blocking unrelated moves", () => {
    const c = sample();
    c.pages[0]!.sections![1]!.questions = [q(200, { condition: { questionId: id(300) } } as Partial<Question>)];
    c.pages[1]!.sections![0]!.questions = [q(300)];
    expect(brokenConditions(c)).toEqual([id(200)]);
    expect("content" in moveQuestion(c, id(102), id(10), 0)).toBe(true);
  });
});

describe("filterQuestions", () => {
  it("matches text, type, mandatory and failed answers", () => {
    const c = sample();
    const ids = (f: Parameters<typeof filterQuestions>[1]) => [...(filterQuestions(c, f) ?? [])].map((x) => x.slice(-3));
    expect(ids({ search: "clean" })).toEqual(["064"]);
    expect(ids({ type: "text" })).toEqual(["065", "066", "0c8"]);
    expect(ids({ mandatory: true })).toEqual(["066"]);
    expect(ids({ failed: true })).toEqual(["064"]);
    expect(filterQuestions(c, {})).toBeNull();
  });
});
