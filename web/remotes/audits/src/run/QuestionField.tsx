import { answerProblem, isChoice, type AnswerQuestion } from "@getaudits/checklist";
import { useEffect, useId, useState, type ReactNode } from "react";
import { needs, type Entry, type Option, type RunQuestion } from "./runModel";

export type QuestionFieldProps = {
  question: RunQuestion;
  entry: Entry | undefined;
  /** Stored photos on the question, for the photo requirement (FR-005-11). */
  photos: number;
  readOnly?: boolean;
  /** Sets the answer; null clears it. Only answers that fit the question are passed on. */
  onValue: (value: unknown) => void;
  onNote: (note: string) => void;
  /** Id of the question's element, so the submit problems list can move focus to it. */
  anchorId?: string;
  /** Attachments for this question (T15), shown under the note. */
  attachments?: ReactNode;
  /** The question's reference picture (019), shown under its text and help. */
  picture?: ReactNode;
};

const COLOUR_LABEL: Record<string, string> = {
  green: "Green",
  red: "Red",
  amber: "Amber",
  blue: "Blue",
  purple: "Purple",
  grey: "Grey",
};

function OptionLabel({ option }: { option: Option }) {
  const colour = option.colour ?? "grey";
  return (
    <span className="ga-audits-option">
      <span className={`ga-audits-option__swatch ga-audits-option__swatch--${colour}`} aria-hidden="true" />
      <span>{option.label || "Untitled answer"}</span>
      <span className="ga-visually-hidden">{COLOUR_LABEL[colour] ?? colour}</span>
    </span>
  );
}

const RATING_WORD: Record<string, string> = {
  stars: "star",
  hearts: "heart",
  thumbs: "thumb",
  faces: "face",
  numeric: "point",
};

/** One question with an accessible control for its type, its note and what it still needs. */
export function QuestionField({ question: q, entry, photos, readOnly = false, onValue, onNote, anchorId, attachments, picture }: QuestionFieldProps) {
  const id = useId();
  const value = entry?.value;
  // Text-like answers keep what the user typed, even when it does not fit yet.
  const [draft, setDraft] = useState<string>(() => (value === null || value === undefined ? "" : String(value)));
  const [problem, setProblem] = useState<string | null>(null);
  const [note, setNote] = useState(entry?.note ?? "");
  const [noteOpen, setNoteOpen] = useState(Boolean(entry?.note));

  useEffect(() => {
    // A reload (conflict) replaces the stored answer; follow it.
    setDraft(value === null || value === undefined ? "" : String(value));
    setNote(entry?.note ?? "");
  }, [value, entry?.note]);

  const helpId = `${id}-help`;
  const problemId = `${id}-problem`;
  const need = needs(q, entry, photos);
  const describedBy = [q.help ? helpId : null, problem ? problemId : null].filter(Boolean).join(" ") || undefined;
  const label = (
    <>
      {q.text?.trim() || "Untitled question"}
      {q.required ? <span className="ga-field__required"> (required)</span> : null}
    </>
  );

  const commit = (next: unknown) => {
    const found = answerProblem(q as AnswerQuestion, next);
    setProblem(found?.message ?? null);
    if (!found) onValue(next);
  };

  const fromText = (raw: string) => {
    setDraft(raw);
    if (raw.trim() === "") {
      setProblem(null);
      onValue(null);
      return;
    }
    if (q.type === "number") {
      const n = Number(raw);
      if (!Number.isFinite(n)) {
        setProblem("Enter a number");
        return;
      }
      commit(n);
      return;
    }
    commit(q.type === "text" ? raw : raw.trim());
  };

  let control: ReactNode;
  let grouped = false;
  const chosen = Array.isArray(value) ? (value as string[]) : [];

  if (isChoice(q) && q.type !== "dropdown") {
    grouped = true;
    const multiple = q.type === "multiple-choice";
    const top = multiple ? (q.maxSelections ?? (q.options ?? []).length) : 1;
    const toggle = (optionId: string, on: boolean) => {
      if (!multiple) commit(on ? [optionId] : null);
      else {
        const next = on ? [...chosen, optionId] : chosen.filter((x) => x !== optionId);
        commit(next.length ? next : null);
      }
    };
    control =
      !multiple && q.display !== "radio" ? (
        <div className="ga-audits-choice">
          {(q.options ?? []).map((o) => (
            <button
              key={o.id}
              type="button"
              className="ga-audits-choice__button"
              aria-pressed={chosen.includes(o.id)}
              data-kind={o.failed ? "failed" : o.na ? "na" : undefined}
              disabled={readOnly}
              onClick={() => toggle(o.id, !chosen.includes(o.id))}
            >
              <OptionLabel option={o} />
            </button>
          ))}
        </div>
      ) : (
        <div className="ga-audits-choice">
          {multiple && q.maxSelections ? <p className="ga-audits-question__hint">{`Choose up to ${top}.`}</p> : null}
          {(q.options ?? []).map((o) => (
            <label key={o.id} className="ga-audits-choice__item">
              <input
                type={multiple ? "checkbox" : "radio"}
                name={`${id}-choice`}
                checked={chosen.includes(o.id)}
                disabled={readOnly || (multiple && !chosen.includes(o.id) && chosen.length >= top)}
                onChange={(e) => toggle(o.id, e.target.checked)}
              />
              <OptionLabel option={o} />
            </label>
          ))}
        </div>
      );
  } else if (q.type === "rating") {
    grouped = true;
    const scale = q.scale ?? 5;
    const word = RATING_WORD[q.style ?? "stars"] ?? "point";
    control = (
      <div className="ga-audits-choice ga-audits-choice--row">
        {Array.from({ length: scale }, (_, i) => i + 1).map((n) => (
          <label key={n} className="ga-audits-choice__item">
            <input type="radio" name={`${id}-rating`} checked={value === n} disabled={readOnly} onChange={() => commit(n)} />
            <span>{q.labels?.[n - 1] || `${n} ${word}${n === 1 ? "" : "s"}`}</span>
          </label>
        ))}
        {value !== null && value !== undefined && !readOnly ? (
          <button type="button" className="ga-audits-link" onClick={() => commit(null)}>
            Clear rating
          </button>
        ) : null}
      </div>
    );
  } else {
    const inputId = `${id}-input`;
    const common = {
      id: inputId,
      className: "ga-input",
      disabled: readOnly,
      "aria-describedby": describedBy,
      "aria-invalid": problem ? true : undefined,
    };
    switch (q.type) {
      case "dropdown":
        control = (
          <select {...common} className="ga-input ga-select" value={chosen[0] ?? ""} onChange={(e) => commit(e.target.value ? [e.target.value] : null)}>
            <option value="">Choose</option>
            {(q.options ?? []).map((o) => (
              <option key={o.id} value={o.id}>
                {`${o.label || "Untitled answer"} (${COLOUR_LABEL[o.colour ?? "grey"] ?? o.colour})`}
              </option>
            ))}
          </select>
        );
        break;
      case "slider": {
        const low = q.min ?? 0;
        const current = typeof value === "number" ? value : null;
        control = (
          <div className="ga-audits-slider">
            <input
              {...common}
              type="range"
              min={low}
              max={q.max ?? 100}
              step={q.step ?? 1}
              value={current ?? q.default ?? low}
              aria-valuetext={current === null ? "Not answered" : `${current}${q.unit ? ` ${q.unit}` : ""}`}
              onChange={(e) => commit(Number(e.target.value))}
            />
            <output htmlFor={inputId}>{current === null ? "Not answered" : `${current}${q.unit ? ` ${q.unit}` : ""}`}</output>
            {current !== null && !readOnly ? (
              <button type="button" className="ga-audits-link" onClick={() => commit(null)}>
                Clear
              </button>
            ) : null}
          </div>
        );
        break;
      }
      case "number":
        control = (
          <span className="ga-audits-number">
            <input
              {...common}
              type="number"
              inputMode={q.format === "integer" ? "numeric" : "decimal"}
              step={q.format === "integer" ? 1 : "any"}
              min={q.min ?? undefined}
              max={q.max ?? undefined}
              value={draft}
              onChange={(e) => fromText(e.target.value)}
            />
            {q.unit || q.format === "percentage" ? <span>{q.unit || "%"}</span> : null}
          </span>
        );
        break;
      case "datetime":
        control = (
          <input
            {...common}
            type={q.mode === "date" ? "date" : q.mode === "time" ? "time" : "datetime-local"}
            value={draft}
            onChange={(e) => fromText(e.target.value)}
          />
        );
        break;
      case "email":
        control = <input {...common} type="email" placeholder={q.placeholder ?? ""} value={draft} onChange={(e) => fromText(e.target.value)} />;
        break;
      case "phone":
        control = (
          <input {...common} type="tel" placeholder={q.placeholder || q.countryCode || ""} value={draft} onChange={(e) => fromText(e.target.value)} />
        );
        break;
      default:
        control =
          q.format === "long" ? (
            <textarea {...common} rows={3} maxLength={q.maxLength ?? 2000} value={draft} onChange={(e) => fromText(e.target.value)} />
          ) : (
            <input {...common} type="text" maxLength={q.maxLength ?? 2000} value={draft} onChange={(e) => fromText(e.target.value)} />
          );
    }
    control = (
      <>
        <label htmlFor={inputId} className="ga-field__label">
          {label}
        </label>
        {q.help ? (
          <p id={helpId} className="ga-audits-question__hint">
            {q.help}
          </p>
        ) : null}
        {picture}
        {control}
      </>
    );
  }

  const extras = (
    <>
      {problem ? (
        <p id={problemId} className="ga-field__error" role="alert">
          {problem}
        </p>
      ) : null}
      {need.comment ? <p className="ga-audits-question__need">This answer needs a comment.</p> : null}
      {need.photo ? <p className="ga-audits-question__need">This answer needs a photo.</p> : null}
      {q.links?.length ? (
        <ul className="ga-audits-question__links">
          {q.links.map((l) => (
            <li key={l.url}>
              <a href={l.url} target="_blank" rel="noreferrer noopener">
                {l.label}
              </a>
            </li>
          ))}
        </ul>
      ) : null}
      {noteOpen || note ? (
        <div className="ga-audits-note">
          <label htmlFor={`${id}-note`} className="ga-field__label">
            Note
          </label>
          <textarea
            id={`${id}-note`}
            className="ga-input"
            rows={2}
            maxLength={2000}
            value={note}
            disabled={readOnly}
            onChange={(e) => {
              setNote(e.target.value);
              onNote(e.target.value);
            }}
          />
        </div>
      ) : !readOnly ? (
        <button type="button" className="ga-audits-link" onClick={() => setNoteOpen(true)}>
          Add a note
        </button>
      ) : null}
      {attachments}
    </>
  );

  if (grouped) {
    return (
      <fieldset id={anchorId} tabIndex={-1} className="ga-audits-question" aria-describedby={describedBy}>
        <legend>{label}</legend>
        {q.help ? (
          <p id={helpId} className="ga-audits-question__hint">
            {q.help}
          </p>
        ) : null}
        {picture}
        {control}
        {extras}
      </fieldset>
    );
  }
  return (
    <div id={anchorId} tabIndex={-1} className="ga-audits-question">
      {control}
      {extras}
    </div>
  );
}
