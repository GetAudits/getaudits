import { describe, expect, it } from "vitest";
import { allQuestions, answerProblem, type AnswerQuestion, type ChecklistContent } from "../src/index";
import DATA from "./answerCases.json";

const questions = new Map(
  allQuestions(DATA.content as unknown as ChecklistContent).map((q) => [q.id, q as AnswerQuestion]),
);

describe("answer checks, the same cases as the service", () => {
  for (const c of DATA.cases) {
    it(`${c.questionId.slice(-2)} ${JSON.stringify(c.value)}`, () => {
      expect(answerProblem(questions.get(c.questionId)!, c.value)?.code ?? null).toBe(c.code);
    });
  }
});
