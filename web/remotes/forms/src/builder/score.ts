/**
 * Which questions show and the score for a set of answers, as the forms service works them out
 * (`services/forms/.../content.py`, BR-003-04). `tests/scoreCases.json` holds cases both run.
 */
import { allQuestions, isChoice, type Content, type Question } from "./model";

/** Choice answers are lists of option ids; number, rating and slider answers are numbers. */
export type Answers = Record<string, string[] | number | null | undefined>;

function shows(q: Question, answers: Answers, shown: Map<string, Question>): boolean {
  const cond = q.condition;
  if (!cond) return true;
  if (!shown.has(cond.questionId)) return false;
  const answer = answers[cond.questionId];
  if (cond.anyOf) return Array.isArray(answer) && answer.some((id) => cond.anyOf!.includes(id));
  if (typeof answer !== "number" || !cond.compare) return false;
  const limit = cond.compare.value;
  return cond.compare.op === "eq" ? answer === limit : cond.compare.op === "gt" ? answer > limit : answer < limit;
}

/** Questions that show for these answers, in reading order. */
export function visibleQuestions(content: Content, answers: Answers): Question[] {
  const shown = new Map<string, Question>();
  for (const q of allQuestions(content)) if (shows(q, answers, shown)) shown.set(q.id, q);
  return [...shown.values()];
}

/** The most a question can score: its best answer, or the best few for multiple choice. */
export function questionMax(q: Question): number {
  if (!isChoice(q)) return 0;
  const scores = (q.options ?? [])
    .filter((o) => !o.na && o.score !== null && o.score !== undefined)
    .map((o) => o.score as number)
    .sort((a, b) => b - a);
  if (scores.length === 0) return 0;
  if (q.type === "multiple-choice") {
    const top = q.maxSelections ?? scores.length;
    return scores.slice(0, top).reduce((a, b) => a + b, 0);
  }
  return scores[0]!;
}

/** Score and maximum: hidden questions and N/A answers count for neither. */
export function score(content: Content, answers: Answers): { score: number; max: number } {
  if (content.scoring === false) return { score: 0, max: 0 };
  let total = 0;
  let max = 0;
  for (const q of visibleQuestions(content, answers)) {
    if (!isChoice(q)) continue;
    const chosen = answers[q.id];
    const picked = (q.options ?? []).filter((o) => Array.isArray(chosen) && chosen.includes(o.id));
    if (picked.some((o) => o.na)) continue;
    max += questionMax(q);
    total += picked.reduce((n, o) => n + (o.score ?? 0), 0);
  }
  return { score: total, max };
}
