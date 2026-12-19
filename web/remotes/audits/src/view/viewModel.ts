/**
 * Submitted audit view rules (005 T16; FR-005-17, 21, 27): section scores, answers as text,
 * submit problems in words, and activity entries in words.
 */
import { isChoice, percentage, questionMax, visibleQuestions, type Problem } from "@getaudits/checklist";
import type { ActivityOut } from "../api/generated/audits/types.gen";
import { valuesOf, type Entries, type RunBox, type RunContent, type RunQuestion } from "../run/runModel";

const COLOUR: Record<string, string> = { green: "Green", red: "Red", amber: "Amber", blue: "Blue", purple: "Purple", grey: "Grey" };

/** Score of one section or subsection's visible choice questions, as the service counts it. */
export function boxScore(content: RunContent, entries: Entries, box: RunBox): { score: number; max: number; percentage: number | null } | null {
  if (content.scoring === false) return null;
  const values = valuesOf(entries);
  const shown = new Set(visibleQuestions(content, values).map((q) => q.id));
  let total = 0;
  let max = 0;
  for (const q of box.questions ?? []) {
    if (!shown.has(q.id) || !isChoice(q)) continue;
    const value = values[q.id];
    const chosen = (q.options ?? []).filter((o) => Array.isArray(value) && value.includes(o.id));
    if (chosen.some((o) => o.na)) continue;
    max += questionMax(q);
    total += chosen.reduce((n, o) => n + (o.score ?? 0), 0);
  }
  if (max === 0) return null;
  return { score: total, max, percentage: percentage(total, max) };
}

/** Whether the answer picked an option marked failed. */
export function isFailed(q: RunQuestion, value: unknown): boolean {
  return isChoice(q) && Array.isArray(value) && (q.options ?? []).some((o) => o.failed && value.includes(o.id));
}

/** The answer as words a reader can check; option colours are written out too. */
export function answerText(q: RunQuestion, value: unknown): string {
  if (value === null || value === undefined || value === "" || (Array.isArray(value) && value.length === 0)) return "Not answered";
  if (isChoice(q) && Array.isArray(value)) {
    return (q.options ?? [])
      .filter((o) => value.includes(o.id))
      .map((o) => `${o.label || "Untitled answer"} (${COLOUR[o.colour ?? "grey"] ?? o.colour})`)
      .join(", ");
  }
  if (q.type === "rating") return `${String(value)} of ${q.scale ?? 5}`;
  if ((q.type === "number" || q.type === "slider") && q.unit) return `${String(value)} ${q.unit}`;
  if (q.type === "number" && q.format === "percentage") return `${String(value)}%`;
  return String(value);
}

export const PROBLEM_TEXT: Record<Problem["code"], string> = {
  required: "needs an answer",
  comment_required: "needs a comment",
  photo_required: "needs a photo",
  uploads_pending: "has files still uploading",
};

const ACTION_TEXT: Record<string, string> = {
  start: "Started the audit",
  answer: "Saved answers",
  attachment_add: "Added an attachment",
  attachment_remove: "Removed an attachment",
  submit: "Submitted the audit",
  reopen: "Reopened the audit",
  archive: "Archived the audit",
  restore: "Restored the audit",
  cancel: "Cancelled the audit",
  occurrence_link_refused: "The schedule link was refused",
};

function detail(item: ActivityOut): string {
  const after = item.after ?? {};
  const before = item.before ?? {};
  const reason = typeof after.reason === "string" ? after.reason : typeof after.archiveReason === "string" ? after.archiveReason : null;
  if (item.action === "answer" && Array.isArray(after.questionIds)) {
    const n = after.questionIds.length;
    return `${n} ${n === 1 ? "question" : "questions"}`;
  }
  if (item.action.startsWith("attachment_")) {
    const name = after.fileName ?? before.fileName;
    return typeof name === "string" ? name : "";
  }
  if (item.action === "submit" && typeof after.percentage === "number") return `${after.percentage}%`;
  return reason ?? "";
}

export function activityText(item: ActivityOut): { what: string; detail: string } {
  return { what: ACTION_TEXT[item.action] ?? item.action.replace(/_/g, " "), detail: detail(item) };
}

/** Which page holds a question, to open it from the problems list. */
export function pageOf(content: RunContent, questionId: string): number {
  return content.pages.findIndex((p) =>
    (p.sections ?? []).some((s) => [s, ...(s.subsections ?? [])].some((b) => (b.questions ?? []).some((q) => q.id === questionId))),
  );
}

export function questionText(content: RunContent, questionId: string): string {
  for (const p of content.pages)
    for (const s of p.sections ?? [])
      for (const b of [s, ...(s.subsections ?? [])])
        for (const q of b.questions ?? []) if (q.id === questionId) return q.text?.trim() || "Untitled question";
  return "A question";
}
