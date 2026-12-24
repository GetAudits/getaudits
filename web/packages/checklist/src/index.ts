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

/**
 * One letter per visible question in reading order, `.` between sections (023 FR-023-05): `f`
 * failed, `n` not applicable, `p` passed or answered, `o` not answered yet. The kit's audit strip
 * draws it; the services build the same text for the audits list and the report.
 */
export function marks(content: ChecklistContent, answers: Answers): string {
  const shown = new Set(visibleQuestions(content, answers).map((q) => q.id));
  const letter = (q: ChecklistQuestion) => {
    const chosen = isChoice(q) ? picked(q, answers[q.id]) : [];
    if (chosen.some((o) => o.failed)) return "f";
    if (empty(answers[q.id])) return "o";
    return chosen.some((o) => o.na) ? "n" : "p";
  };
  return content.pages
    .flatMap((p) => (p.sections ?? []).flatMap((s) => [s, ...(s.subsections ?? [])]))
    .map((box) => (box.questions ?? []).filter((q) => shown.has(q.id)).map(letter).join(""))
    .filter(Boolean)
    .join(".");
}

/** Percentage to one decimal, half up (BR-003-04), or null when nothing can be scored. The
 * audits service computes it the same way, so both agree on every value. */
export function percentage(total: number, max: number): number | null {
  return max > 0 ? Math.round((total * 1000) / max) / 10 : null;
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

/** The question fields answer checks read; the full content types fit it. */
export type AnswerQuestion = ChecklistQuestion & {
  format?: string;
  maxLength?: number;
  min?: number | null;
  max?: number | null;
  step?: number;
  scale?: number;
  mode?: "date" | "datetime" | "time";
};

export type AnswerProblem = { code: string; message: string };

const EMAIL = /^[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s.]{2,}$/;
const PHONE = /^\+?[0-9][0-9 ()-]{4,23}[0-9]$/;
const DATE = "(\\d{4})-(\\d{1,2})-(\\d{1,2})";
const TIME = "(\\d{1,2}):(\\d{1,2})";
const DATE_FORMATS: Record<string, RegExp> = {
  date: new RegExp(`^${DATE}$`),
  time: new RegExp(`^${TIME}$`),
  datetime: new RegExp(`^${DATE}T${TIME}$`),
};

/** True when the text is a real date, time or both, as Python's `strptime` reads them. */
function validDateTime(mode: string, text: string): boolean {
  const m = DATE_FORMATS[mode]?.exec(text);
  if (!m) return false;
  const parts = m.slice(1).map(Number);
  const okDate = (y: number, mo: number, d: number) => {
    const at = new Date(Date.UTC(y, mo - 1, d));
    return mo >= 1 && mo <= 12 && at.getUTCFullYear() === y && at.getUTCMonth() === mo - 1 && at.getUTCDate() === d;
  };
  const okTime = (h: number, mi: number) => h <= 23 && mi <= 59;
  if (mode === "date") return okDate(parts[0]!, parts[1]!, parts[2]!);
  if (mode === "time") return okTime(parts[0]!, parts[1]!);
  return okDate(parts[0]!, parts[1]!, parts[2]!) && okTime(parts[3]!, parts[4]!);
}

function rangeProblem(value: number, low: number | null | undefined, high: number | null | undefined): AnswerProblem | null {
  if ((low !== null && low !== undefined && value < low) || (high !== null && high !== undefined && value > high)) {
    return { code: "out_of_range", message: `The answer must be between ${low ?? "any"} and ${high ?? "any"}` };
  }
  return null;
}

/**
 * Why an answer does not fit its question, or null when it does (005 BR-005-05). It mirrors
 * `validate_answer` in the shared Python package, so the run screen never sends an answer the
 * service refuses; null and undefined clear an answer and always fit.
 */
export function answerProblem(q: AnswerQuestion, value: unknown): AnswerProblem | null {
  if (value === null || value === undefined) return null;
  if (isChoice(q)) {
    if (!Array.isArray(value) || !value.every((v) => typeof v === "string")) {
      return { code: "wrong_type", message: "Choose from the options" };
    }
    const ids = new Set((q.options ?? []).map((o) => o.id));
    if (value.some((v) => !ids.has(v))) return { code: "unknown_option", message: "An option is not part of this question" };
    if (new Set(value).size !== value.length) return { code: "duplicate_option", message: "An option is chosen twice" };
    const top = q.type === "multiple-choice" ? (q.maxSelections ?? (q.options ?? []).length) : 1;
    if (value.length > top) return { code: "too_many", message: `Choose at most ${top}` };
    return null;
  }
  if (q.type === "number" || q.type === "rating" || q.type === "slider") {
    if (typeof value !== "number" || !Number.isFinite(value)) return { code: "wrong_type", message: "Enter a number" };
    if (q.type === "number") {
      if (q.format === "integer" && !Number.isInteger(value)) return { code: "not_integer", message: "Enter a whole number" };
      return rangeProblem(value, q.min, q.max);
    }
    if (q.type === "rating") {
      if (!Number.isInteger(value)) return { code: "not_integer", message: "Choose a whole rating" };
      return rangeProblem(value, 1, q.scale ?? 5);
    }
    const low = q.min ?? 0;
    const out = rangeProblem(value, low, q.max ?? 100);
    if (out) return out;
    const steps = (value - low) / (q.step ?? 1);
    return Math.abs(steps - Math.round(steps)) > 1e-9 ? { code: "off_step", message: `Move in steps of ${q.step ?? 1}` } : null;
  }
  if (typeof value !== "string") return { code: "wrong_type", message: "Enter text" };
  const limit = q.type === "text" ? (q.maxLength ?? 2000) : 320;
  if (value.length > limit) return { code: "too_long", message: `Use at most ${limit} characters` };
  if (q.type === "email" && !EMAIL.test(value)) return { code: "invalid_email", message: "Enter an email address" };
  if (q.type === "phone" && !PHONE.test(value)) return { code: "invalid_phone", message: "Enter a phone number" };
  if (q.type === "datetime" && !validDateTime(q.mode ?? "datetime", value)) {
    return { code: "invalid_date", message: "Enter a valid date or time" };
  }
  return null;
}
