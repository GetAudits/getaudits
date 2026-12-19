import { describe, expect, it } from "vitest";
import type { Content } from "../src/builder/model";
import { score, visibleQuestions, type Answers } from "../src/builder/score";
import DATA from "./scoreCases.json";

const content = DATA.content as unknown as Content;

describe("preview scoring, the same cases as the service", () => {
  for (const c of DATA.cases) {
    it(c.name, () => {
      const answers = c.answers as Answers;
      expect(visibleQuestions(content, answers).map((q) => q.id)).toEqual(c.visible);
      expect(score(content, answers)).toEqual({ score: c.score, max: c.max });
    });
  }

  it("scores nothing when scoring is off", () => {
    expect(score({ ...content, scoring: false }, {})).toEqual({ score: 0, max: 0 });
  });
});
