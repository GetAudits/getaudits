/**
 * Run screen rules as pure functions (005 T13; FR-005-08 to 11, 16): answers as values, progress,
 * which pages and sections a search finds, and what a question still needs.
 */
import { isChoice, percentage, rating, score, visibleQuestions, type Answers } from "@getaudits/checklist";
import type { AuditOut } from "../api/generated/audits/types.gen";

export type Option = {
  id: string;
  label?: string;
  colour?: string;
  score?: number | null;
  na?: boolean;
  failed?: boolean;
  requireComment?: boolean;
  requirePhoto?: boolean;
};

/** The question fields the run screen reads; the stored content carries them all. */
export type RunQuestion = {
  id: string;
  type: string;
  text?: string;
  help?: string;
  /** The reference picture (019 FR-019-04); the run reads it through a short-lived link. */
  picture?: { key: string; name: string; contentType: string } | null;
  required?: boolean;
  condition?: { questionId: string; anyOf?: string[] | null; compare?: { op: "eq" | "gt" | "lt"; value: number } | null } | null;
  options?: Option[];
  maxSelections?: number | null;
  minSelections?: number;
  display?: "button" | "radio";
  format?: string;
  unit?: string;
  min?: number | null;
  max?: number | null;
  step?: number;
  default?: number | null;
  defaultText?: string;
  maxLength?: number;
  placeholder?: string;
  countryCode?: string | null;
  style?: string;
  scale?: number;
  labels?: string[];
  mode?: "date" | "datetime" | "time";
  links?: { label: string; url: string }[];
};

export type RunBox = { id: string; title?: string; help?: string; questions?: RunQuestion[] };
export type RunSection = RunBox & { subsections?: RunBox[] };
export type RunPage = { id: string; title?: string; sections?: RunSection[] };
export type RunContent = { scoring?: boolean; pages: RunPage[] };

export type Entry = { value?: unknown; note?: string | null };
export type Entries = Record<string, Entry>;

export function contentOf(audit: AuditOut): RunContent {
  return audit.content as unknown as RunContent;
}

/** The stored answers as `{questionId: {value, note}}`. */
export function entriesOf(audit: AuditOut): Entries {
  const out: Entries = {};
  for (const [id, a] of Object.entries(audit.answers)) out[id] = { value: a.value, note: a.note ?? null };
  return out;
}

export function valuesOf(entries: Entries): Answers {
  const out: Answers = {};
  for (const [id, e] of Object.entries(entries)) out[id] = e.value as Answers[string];
  return out;
}

function answered(value: unknown): boolean {
  return !(value === null || value === undefined || value === "" || (Array.isArray(value) && value.length === 0));
}

/** FR-005-08: answered of the required questions that show. */
export function progress(content: RunContent, entries: Entries): { answered: number; required: number } {
  const shown = visibleQuestions(content, valuesOf(entries)).filter((q) => q.required);
  return { answered: shown.filter((q) => answered(entries[q.id]?.value)).length, required: shown.length };
}

/** The next shown, required question without an answer after `current`, going round to the top (029). */
export function nextOpen(content: RunContent, entries: Entries, current: string | null): string | null {
  const shown = visibleQuestions(content, valuesOf(entries));
  const at = shown.findIndex((q) => q.id === current);
  const order = [...shown.slice(at + 1), ...shown.slice(0, at + 1)];
  return order.find((q) => q.required && !answered(entries[q.id]?.value))?.id ?? null;
}

/** FR-005-16: the running score as the server works it out; the server's is the record. */
export function runningScore(content: RunContent, entries: Entries) {
  const result = score(content, valuesOf(entries));
  const pct = percentage(result.score, result.max);
  return { ...result, percentage: pct, rating: rating(pct) };
}

export function sectionTitle(s: RunBox, fallback = "Untitled section"): string {
  return s.title?.trim() || fallback;
}

export function pageTitle(p: RunPage, index: number): string {
  return p.title?.trim() || `Page ${index + 1}`;
}

/** FR-005-08 "Search sections": pages with the sections whose titles match, case ignored. */
export function searchSections(content: RunContent, text: string): { pageIndex: number; sectionIds: string[] }[] {
  const needle = text.trim().toLowerCase();
  return content.pages
    .map((p, pageIndex) => ({
      pageIndex,
      sectionIds: (p.sections ?? [])
        .filter((s) => !needle || [s, ...(s.subsections ?? [])].some((b) => (b.title ?? "").toLowerCase().includes(needle)))
        .map((s) => s.id),
    }))
    .filter((r) => r.sectionIds.length > 0);
}

/** FR-005-11: what the chosen options still ask for, until it is met. */
export function needs(q: RunQuestion, entry: Entry | undefined, photos: number): { comment: boolean; photo: boolean } {
  if (!isChoice(q) || !Array.isArray(entry?.value)) return { comment: false, photo: false };
  const chosen = (q.options ?? []).filter((o) => (entry.value as string[]).includes(o.id));
  return {
    comment: chosen.some((o) => o.requireComment) && !entry.note,
    photo: chosen.some((o) => o.requirePhoto) && photos === 0,
  };
}

/** Number of visible questions on each page that still need an answer, for the page list. */
export function openOnPage(content: RunContent, entries: Entries): number[] {
  const shown = new Set(visibleQuestions(content, valuesOf(entries)).map((q) => q.id));
  return content.pages.map((p) =>
    (p.sections ?? [])
      .flatMap((s) => [...(s.questions ?? []), ...(s.subsections ?? []).flatMap((b) => b.questions ?? [])])
      .filter((q) => shown.has(q.id) && q.required && !answered(entries[q.id]?.value)).length,
  );
}
