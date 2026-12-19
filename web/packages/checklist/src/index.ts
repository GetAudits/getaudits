/**
 * Checklist content rules shared by the forms preview and the audits run screen (005 T10, plan
 * A15). They mirror `services/shared/src/getaudits_shared/checklist.py` and the audits service's
 * `submit.py`, so a screen shows the same visibility, score and submit problems the server records;
 * `tests/scoreCases.json` is run by both. The server stays the record: it scores again on save and
 * on submit.
 *
 * The types are structural and list only what these rules read, so the forms remote's full content
 * types and the audits remote's generated ones both fit.
 */

export type Compare = { op: "eq" | "gt" | "lt"; value: number };

export type Condition = {
  questionId: string;
  anyOf?: string[] | null;
  compare?: Compare | null;
};

export type ChecklistOption = {
  id: string;
  score?: number | null;
  na?: boolean;
  failed?: boolean;
  requireComment?: boolean;
  requirePhoto?: boolean;
};

export type ChecklistQuestion = {
  id: string;
  type: string;
  required?: boolean;
  condition?: Condition | null;
  options?: ChecklistOption[];
  maxSelections?: number | null;
};

export type ChecklistSubsection = { questions?: ChecklistQuestion[] };
export type ChecklistSection = ChecklistSubsection & { subsections?: ChecklistSubsection[] };
export type ChecklistPage = { sections?: ChecklistSection[] };
export type ChecklistContent = { scoring?: boolean; pages: ChecklistPage[] };

/** Choice answers are lists of option ids; number, rating and slider answers are numbers. */
export type AnswerValue = string[] | string | number | null | undefined;
export type Answers = Record<string, AnswerValue>;

export const CHOICE_TYPES: ReadonlySet<string> = new Set([
  "dropdown",
  "single-choice",
  "multiple-choice",
]);

export function isChoice(q: ChecklistQuestion): boolean {
  return CHOICE_TYPES.has(q.type);
}

/** Every question in reading order: page, section, its questions, then its sub-sections. */
export function allQuestions<Q extends ChecklistQuestion>(content: {
  pages: { sections?: { questions?: Q[]; subsections?: { questions?: Q[] }[] }[] }[];
}): Q[] {
  const out: Q[] = [];
  for (const page of content.pages) {
    for (const section of page.sections ?? []) {
      out.push(...(section.questions ?? []));
      for (const sub of section.subsections ?? []) out.push(...(sub.questions ?? []));
    }
  }
  return out;
}

function shows(q: ChecklistQuestion, answers: Answers, shown: ReadonlySet<string>): boolean {
  const cond = q.condition;
  if (!cond) return true;
  if (!shown.has(cond.questionId)) return false;
  const answer = answers[cond.questionId];
  if (cond.anyOf) {
    const anyOf = cond.anyOf;
    return Array.isArray(answer) && answer.some((id) => anyOf.includes(id));
  }
  if (typeof answer !== "number" || !cond.compare) return false;
  const limit = cond.compare.value;
  if (cond.compare.op === "eq") return answer === limit;
  return cond.compare.op === "gt" ? answer > limit : answer < limit;
}

/** Questions that show for these answers, in reading order (FR-005-10). */
export function visibleQuestions<Q extends ChecklistQuestion>(
  content: { pages: { sections?: { questions?: Q[]; subsections?: { questions?: Q[] }[] }[] }[] },
  answers: Answers,
): Q[] {
  const shown = new Set<string>();
  const out: Q[] = [];
  for (const q of allQuestions(content)) {
    if (shows(q, answers, shown)) {
      shown.add(q.id);
      out.push(q);
    }
  }
  return out;
}

/** The most a question can score: its best answer, or the best few for multiple choice. */
export function questionMax(q: ChecklistQuestion): number {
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
  return scores[0] ?? 0;
}

function picked(q: ChecklistQuestion, answer: AnswerValue): ChecklistOption[] {
  if (!Array.isArray(answer)) return [];
  return (q.options ?? []).filter((o) => answer.includes(o.id));
}

/** Score and maximum (BR-003-04): hidden questions and N/A answers count for neither. */
export function score(content: ChecklistContent, answers: Answers): { score: number; max: number } {
  if (content.scoring === false) return { score: 0, max: 0 };
  let total = 0;
  let max = 0;
  for (const q of visibleQuestions(content, answers)) {
    if (!isChoice(q)) continue;
    const chosen = picked(q, answers[q.id]);
    if (chosen.some((o) => o.na)) continue;
    max += questionMax(q);
    total += chosen.reduce((n, o) => n + (o.score ?? 0), 0);
  }
  return { score: total, max };
}

/** Ids of visible choice questions answered with an option marked failed. */
export function failedQuestions(content: ChecklistContent, answers: Answers): string[] {
  return visibleQuestions(content, answers)
    .filter((q) => isChoice(q) && picked(q, answers[q.id]).some((o) => o.failed))
    .map((q) => q.id);
}

/** Percentage to two places, or null when nothing can be scored. */
export function percentage(total: number, max: number): number | null {
  return max > 0 ? Math.round((total / max) * 10000) / 100 : null;
}

export type Rating = "good" | "needs_improvement" | "poor" | "not_scored";

/** Band from the percentage (FR-005-25): 90 and above good, 70 and above needs improvement. */
export function rating(value: number | null): Rating {
  if (value === null) return "not_scored";
  if (value >= 90) return "good";
  return value >= 70 ? "needs_improvement" : "poor";
}

export type ProblemCode = "required" | "comment_required" | "photo_required" | "uploads_pending";
export type Problem = { questionId: string; code: ProblemCode };

function empty(value: AnswerValue): boolean {
  return value === null || value === undefined || value === "" || (Array.isArray(value) && value.length === 0);
}

/**
 * What stops a submit (FR-005-17, AC-005-03, 04), in reading order, as the service checks it:
 * a required question with no answer, a chosen option asking for a note or a photo that is
 * missing, and attachments still uploading. `notes`, `photos` and `pending` are per question.
 */
export function problems(
  content: ChecklistContent,
  answers: Answers,
  extra: {
    notes?: Record<string, string | null | undefined>;
    photos?: Record<string, number>;
    pending?: Record<string, number>;
  } = {},
): Problem[] {
  const out: Problem[] = [];
  for (const q of visibleQuestions(content, answers)) {
    const value = answers[q.id];
    if (q.required && empty(value)) out.push({ questionId: q.id, code: "required" });
    if (isChoice(q)) {
      const chosen = picked(q, value);
      if (chosen.some((o) => o.requireComment) && !extra.notes?.[q.id]) {
        out.push({ questionId: q.id, code: "comment_required" });
      }
      if (chosen.some((o) => o.requirePhoto) && !extra.photos?.[q.id]) {
        out.push({ questionId: q.id, code: "photo_required" });
      }
    }
    if (extra.pending?.[q.id]) out.push({ questionId: q.id, code: "uploads_pending" });
  }
  return out;
}
