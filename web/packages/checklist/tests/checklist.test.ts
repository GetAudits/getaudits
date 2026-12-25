import { describe, expect, it } from "vitest";
import {
  failedQuestions,
  percentage,
  problems,
  rating,
  score,
  visibleQuestions,
  type Answers,
  type ChecklistContent,
  marks,
} from "../src/index";
import MARKS from "./marksCases.json";
import SCORE from "./scoreCases.json";
import SUBMIT from "./submitCases.json";

const scoreContent = SCORE.content as unknown as ChecklistContent;
const submitContent = SUBMIT.content as unknown as ChecklistContent;

describe("visibility, score and failed answers, the same cases as the services", () => {
  for (const c of SCORE.cases) {
    it(c.name, () => {
      const answers = c.answers as Answers;
      expect(visibleQuestions(scoreContent, answers).map((q) => q.id)).toEqual(c.visible);
      expect(score(scoreContent, answers)).toEqual({ score: c.score, max: c.max });
      expect(failedQuestions(scoreContent, answers)).toEqual(c.failed);
    });
  }

  it("scores nothing when scoring is off", () => {
    expect(score({ ...scoreContent, scoring: false }, {})).toEqual({ score: 0, max: 0 });
  });
});

describe("submit problems, the same cases as the audits service", () => {
  for (const c of SUBMIT.cases) {
    it(c.name, () => {
      const found = problems(submitContent, c.answers as Answers, {
        notes: c.notes as Record<string, string>,
        photos: c.photos as Record<string, number>,
        pending: c.pending as Record<string, number>,
      });
      expect(found).toEqual(c.problems);
    });
  }
});

describe("percentage and rating", () => {
  it("rounds to two places and has none without a maximum", () => {
    for (const [total, max, expected] of SUBMIT.percentages) {
      expect(percentage(total as number, max as number)).toBe(expected);
    }
  });

  it("bands like the list", () => {
    for (const [value, expected] of SUBMIT.ratings) {
      expect(rating(value as number | null)).toBe(expected);
    }
  });
});

describe("marks, the same cases as the services (023 FR-023-05)", () => {
  for (const c of MARKS.cases) {
    it(c.name, () => {
      expect(marks(MARKS.content as unknown as ChecklistContent, c.answers as Answers)).toBe(c.marks);
    });
  }
});
