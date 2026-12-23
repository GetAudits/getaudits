/**
 * Editing one question in the field settings dialog (003 T14; FR-003-12 to 15, 20). Number inputs
 * and answer scores are kept as typed text while editing and checked by `finishEditing`, with the
 * same limits the service applies to saved content.
 */
import type { FavouriteOut } from "../../api/generated/forms/types.gen";
import { isChoice, newId, type Option, type Question } from "../model";

export type Editing = {
  q: Question;
  /** Number settings as typed, by setting name. */
  nums: Record<string, string>;
  /** Answer scores as typed, by option id. */
  scores: Record<string, string>;
};

export type PresetOption = { label: string; score: number | null; failed?: boolean; na?: boolean; colour?: string };
export type Preset = { name: string; options: PresetOption[] };

/** Number settings for each type, with the names used in messages. */
export const NUMBER_SETTINGS: Record<string, { key: string; label: string }[]> = {
  number: [
    { key: "min", label: "Minimum" },
    { key: "max", label: "Maximum" },
    { key: "default", label: "Default value" },
  ],
  slider: [
    { key: "min", label: "Minimum" },
    { key: "max", label: "Maximum" },
    { key: "step", label: "Step" },
    { key: "default", label: "Default value" },
  ],
  text: [{ key: "maxLength", label: "Maximum length" }],
  "multiple-choice": [
    { key: "minSelections", label: "Minimum selections" },
    { key: "maxSelections", label: "Maximum selections" },
  ],
};

const MAX_LINKS = 5;

export function newQuestion(type: string, defaults: Record<string, unknown>): Question {
  return { ...structuredClone(defaults), type, id: newId() } as Question;
}

export function startEditing(question: Question): Editing {
  const q = structuredClone(question);
  const record = q as unknown as Record<string, unknown>;
  const nums: Record<string, string> = {};
  for (const { key } of NUMBER_SETTINGS[q.type] ?? []) {
    const value = record[key];
    nums[key] = value === null || value === undefined ? "" : String(value);
  }
  if (q.condition?.compare) nums.compareValue = String(q.condition.compare.value);
  const scores: Record<string, string> = {};
  if (isChoice(q)) for (const o of q.options ?? []) scores[o.id] = o.score === null || o.score === undefined ? "" : String(o.score);
  return { q, nums, scores };
}

/** Replace the answers with a preset's, each with a new id (FR-003-15). */
export function applyPreset(e: Editing, preset: Preset): void {
  if (!isChoice(e.q)) return;
  const options: Option[] = preset.options.map((p) => ({
    id: newId(),
    label: p.label,
    colour: (p.colour ?? "grey") as Option["colour"],
    score: p.score,
    failed: p.failed ?? false,
    na: p.na ?? false,
    requirePhoto: false,
    requireComment: false,
  }));
  e.q.options = options;
  e.scores = Object.fromEntries(options.map((o) => [o.id, o.score === null || o.score === undefined ? "" : String(o.score)]));
}

type Errors = Record<string, string>;

function readNumber(
  e: Editing,
  key: string,
  label: string,
  errors: Errors,
  opts: { required?: boolean; integer?: boolean } = {},
): number | null {
  const raw = (e.nums[key] ?? "").trim();
  if (raw === "") {
    if (opts.required) errors[key] = `${label} must be a number.`;
    return null;
  }
  const value = Number(raw);
  if (!Number.isFinite(value) || (opts.integer && !Number.isInteger(value))) {
    errors[key] = opts.integer ? `${label} must be a whole number.` : `${label} must be a number.`;
    return null;
  }
  return value;
}

/** The finished question, or what to fix, keyed by the field to show it on. */
export function finishEditing(e: Editing, scoring: boolean): { question: Question } | { errors: Errors } {
  const errors: Errors = {};
  const q = structuredClone(e.q) as Question & Record<string, unknown>;
  q.text = (q.text ?? "").trim();
  q.help = (q.help ?? "").trim();
  if (!q.text) errors.text = "Enter the question.";
  q.defaultComments = (q.defaultComments ?? []).map((c) => c.trim()).filter(Boolean);
  const links = (q.links ?? []).map((l) => ({ label: l.label.trim(), url: l.url.trim() }));
  if (links.length > MAX_LINKS) errors.links = `Add at most ${MAX_LINKS} links.`;
  links.forEach((link, i) => {
    if (!link.label) errors[`link-${i}-label`] = `Enter a label for link ${i + 1}.`;
    if (!/^https:\/\/\S+$/.test(link.url)) errors[`link-${i}-url`] = `Link ${i + 1} must start with https://.`;
  });
  q.links = links;
  // 019 BR-019-02: notify and action required apply to failed answers only.
  if (isChoice(q) && !(q.options ?? []).some((o) => o.failed)) {
    q.actionRequired = false;
    q.notifyOnFail = { userIds: [], roleIds: [] };
  }

  switch (q.type) {
    case "number": {
      const min = readNumber(e, "min", "Minimum", errors);
      const max = readNumber(e, "max", "Maximum", errors);
      const def = readNumber(e, "default", "Default value", errors);
      if (min !== null && max !== null && min > max) errors.min = "Minimum must not be more than maximum.";
      else if (def !== null && ((min !== null && def < min) || (max !== null && def > max))) {
        errors.default = "Default value must be between the minimum and maximum.";
      }
      Object.assign(q, { min, max, default: def });
      break;
    }
    case "slider": {
      const min = readNumber(e, "min", "Minimum", errors, { required: true });
      const max = readNumber(e, "max", "Maximum", errors, { required: true });
      const step = readNumber(e, "step", "Step", errors, { required: true });
      const def = readNumber(e, "default", "Default value", errors);
      if (min !== null && max !== null && min >= max) errors.min = "Minimum must be less than maximum.";
      if (step !== null && step <= 0) errors.step = "Step must be more than 0.";
      if (def !== null && min !== null && max !== null && (def < min || def > max)) {
        errors.default = "Default value must be between the minimum and maximum.";
      }
      Object.assign(q, { min: min ?? 0, max: max ?? 100, step: step ?? 1, default: def });
      break;
    }
    case "text": {
      const raw = (e.nums.maxLength ?? "").trim();
      const value = Number(raw);
      if (raw === "" || !Number.isInteger(value) || value < 1 || value > 10000) {
        errors.maxLength = "Maximum length must be a whole number from 1 to 10000.";
      } else q.maxLength = value;
      break;
    }
    case "phone": {
      const code = (q.countryCode ?? "").trim();
      if (code && !/^\+[0-9]{1,4}$/.test(code)) errors.countryCode = "Country code must look like +44.";
      q.countryCode = code || null;
      break;
    }
    case "rating": {
      const labels = (q.labels ?? []).map((l) => l.trim()).filter(Boolean);
      if (labels.length > (q.scale ?? 5)) errors.labels = `Give at most ${q.scale ?? 5} labels.`;
      q.labels = labels;
      break;
    }
    default:
      break;
  }

  const cond = q.condition;
  if (cond?.anyOf) {
    if (cond.anyOf.length === 0) errors.condition = "Choose at least one answer for the condition.";
    q.condition = { questionId: cond.questionId, anyOf: cond.anyOf };
  } else if (cond?.compare) {
    const raw = (e.nums.compareValue ?? "").trim();
    const value = Number(raw);
    if (raw === "" || !Number.isFinite(value)) errors.compareValue = "Enter a number to compare with.";
    q.condition = { questionId: cond.questionId, compare: { op: cond.compare.op, value: Number.isFinite(value) ? value : 0 } };
  } else {
    q.condition = null;
  }

  if (isChoice(q)) {
    const options = q.options ?? [];
    q.options = options.map((o, i) => {
      let score: number | null = null;
      const raw = (e.scores[o.id] ?? "").trim();
      if (scoring && !o.na && raw !== "") {
        const value = Number(raw);
        if (!Number.isFinite(value) || value < 0 || value > 100) {
          errors[`score-${o.id}`] = `Score for answer ${i + 1} must be from 0 to 100.`;
        } else score = value;
      }
      return { ...o, label: (o.label ?? "").trim(), score };
    });
    if (q.type === "multiple-choice") {
      const min = readNumber(e, "minSelections", "Minimum selections", errors, { integer: true }) ?? 0;
      const max = readNumber(e, "maxSelections", "Maximum selections", errors, { integer: true });
      if (min < 0) errors.minSelections = "Minimum selections must not be below 0.";
      else if (max !== null && max < 1) errors.maxSelections = "Maximum selections must be at least 1.";
      else if (max !== null && min > max) errors.minSelections = "Minimum selections must not be more than maximum selections.";
      else if (max !== null && max > options.length) errors.maxSelections = "Maximum selections must not be more than the number of answers.";
      else if (min > options.length) errors.minSelections = "Minimum selections must not be more than the number of answers.";
      Object.assign(q, { minSelections: min, maxSelections: max });
    }
  }

  return Object.keys(errors).length ? { errors } : { question: q };
}

/** What a favourite keeps: the field and its settings, not its id or condition (FR-003-20). */
export function toFavouriteSettings(q: Question): Record<string, unknown> {
  const settings: Record<string, unknown> = { ...structuredClone(q) };
  delete settings.id;
  delete settings.condition;
  delete settings.incidentRole;
  return settings;
}

/** A new question from a favourite, with new ids for it and its answers (AC-003-09). */
/** A single choice question already holding a saved answer set (018 FR-018-18). */
export function fromPreset(preset: Preset, defaults: Record<string, unknown>): Question {
  const editing = startEditing(newQuestion("single-choice", defaults));
  applyPreset(editing, preset);
  return editing.q;
}

export function fromFavourite(fav: FavouriteOut): Question {
  const q = { ...structuredClone(fav.settings), type: fav.fieldType, id: newId(), condition: null } as Question;
  // A role belongs to one question of an incident checklist, so a favourite never brings one
  // (CodeAnt, PR #370), even if it was stored with it.
  delete (q as { incidentRole?: unknown }).incidentRole;
  if (isChoice(q)) q.options = (q.options ?? []).map((o) => ({ ...o, id: newId() }));
  return q;
}
