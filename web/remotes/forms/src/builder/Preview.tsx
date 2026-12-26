import { Button } from "@getaudits/ui-kit";
import { PhoneFrame } from "./PhoneFrame";
import { useId, useState, type ReactNode } from "react";
import { isChoice, questionLabel, type Content, type Page, type Question } from "./model";
import { score, visibleQuestions, type Answers } from "@getaudits/checklist";

type Values = Record<string, string>;

function pageQuestionIds(page: Page): Set<string> {
  const ids = new Set<string>();
  for (const s of page.sections ?? []) {
    for (const q of s.questions ?? []) ids.add(q.id);
    for (const sub of s.subsections ?? []) for (const q of sub.questions ?? []) ids.add(q.id);
  }
  return ids;
}

function Field({ q, answers, values, setAnswer, setValue }: {
  q: Question;
  answers: Answers;
  values: Values;
  setAnswer: (id: string, answer: string[] | number | null) => void;
  setValue: (id: string, value: string) => void;
}) {
  const id = useId();
  const label = (
    <>
      {questionLabel(q)}
      {q.required ? <span className="ga-field__required"> (required)</span> : null}
    </>
  );
  const help = q.help ? <p className="ga-forms-card__meta">{q.help}</p> : null;
  const chosen = (answers[q.id] as string[] | undefined) ?? [];
  const nameId = `${id}-name`;
  let control: ReactNode;

  if (isChoice(q) && q.type !== "dropdown") {
    const multiple = q.type === "multiple-choice";
    return (
      <div className="ga-preview__question" role={multiple ? "group" : "radiogroup"} aria-labelledby={nameId}>
        <div>
          <p id={nameId} className="ga-preview__name">{label}</p>
          {help}
        </div>
        <div className="ga-preview__answers">
        {(q.options ?? []).map((o) => (
          <label key={o.id} className="ga-preview__option">
            <input
              type={multiple ? "checkbox" : "radio"}
              name={`${id}-${q.id}`}
              checked={chosen.includes(o.id)}
              onChange={(e) => {
                const on = e.target.checked;
                if (!multiple) setAnswer(q.id, [o.id]);
                else setAnswer(q.id, on ? [...chosen, o.id] : chosen.filter((x) => x !== o.id));
              }}
            />{" "}
            {o.label || "Untitled answer"}
          </label>
        ))}
        </div>
      </div>
    );
  }
  if (q.type === "rating") {
    const scale = q.scale ?? 5;
    const current = answers[q.id];
    return (
      <div className="ga-preview__question" role="radiogroup" aria-labelledby={nameId}>
        <div>
          <p id={nameId} className="ga-preview__name">{label}</p>
          {help}
        </div>
        <div className="ga-preview__answers">
          {Array.from({ length: scale }, (_, i) => i + 1).map((n) => (
            <label key={n} className="ga-preview__option">
              <input type="radio" name={`${id}-${q.id}`} checked={current === n} onChange={() => setAnswer(q.id, n)} />{" "}
              {q.labels?.[n - 1] || String(n)}
            </label>
          ))}
        </div>
      </div>
    );
  }

  const inputId = `${id}-input`;
  const common = { id: inputId, className: "ga-input", value: values[q.id] ?? "" };
  switch (q.type) {
    case "dropdown":
      control = (
        <select {...common} className="ga-select" value={chosen[0] ?? ""} onChange={(e) => setAnswer(q.id, e.target.value ? [e.target.value] : null)}>
          <option value="">Choose</option>
          {(q.options ?? []).map((o) => (
            <option key={o.id} value={o.id}>
              {o.label || "Untitled answer"}
            </option>
          ))}
        </select>
      );
      break;
    case "number":
    case "slider": {
      const numeric = (raw: string) => {
        setValue(q.id, raw);
        const n = Number(raw);
        setAnswer(q.id, raw.trim() !== "" && Number.isFinite(n) ? n : null);
      };
      control =
        q.type === "slider" ? (
          <input {...common} type="range" min={q.min ?? 0} max={q.max ?? 100} step={q.step ?? 1} value={values[q.id] ?? String(q.default ?? q.min ?? 0)} onChange={(e) => numeric(e.target.value)} />
        ) : (
          <input {...common} type="number" step="any" min={q.min ?? undefined} max={q.max ?? undefined} onChange={(e) => numeric(e.target.value)} />
        );
      break;
    }
    case "datetime":
      control = <input {...common} type={q.mode === "date" ? "date" : q.mode === "time" ? "time" : "datetime-local"} onChange={(e) => setValue(q.id, e.target.value)} />;
      break;
    case "email":
      control = <input {...common} type="email" placeholder={q.placeholder ?? ""} onChange={(e) => setValue(q.id, e.target.value)} />;
      break;
    case "phone":
      control = <input {...common} type="tel" placeholder={q.placeholder || q.countryCode || ""} onChange={(e) => setValue(q.id, e.target.value)} />;
      break;
    case "text":
      control =
        q.format === "long" ? (
          <textarea {...common} maxLength={q.maxLength ?? 2000} rows={3} onChange={(e) => setValue(q.id, e.target.value)} />
        ) : (
          <input {...common} type="text" maxLength={q.maxLength ?? 2000} onChange={(e) => setValue(q.id, e.target.value)} />
        );
      break;
    default:
      control = null;
  }
  return (
    <div className="ga-preview__question">
      <div>
        <label htmlFor={inputId} className="ga-preview__name">
          {label}
        </label>
        {help}
      </div>
      {control}
    </div>
  );
}

type Device = "full" | "phone";
const DEVICES: { value: Device; label: string }[] = [
  { value: "full", label: "Full width" },
  { value: "phone", label: "Phone" },
];

/**
 * The draft or a version as an auditor sees it, filling the window or in a phone frame: page by page, conditional questions appearing
 * as answers are chosen, the score totalled (FR-003-21, AC-003-10). Nothing is saved.
 */
export function Preview({ content }: { content: Content }) {
  const [device, setDevice] = useState<Device>("full");
  const [pageIndex, setPageIndex] = useState(0);
  const [answers, setAnswers] = useState<Answers>({});
  const [values, setValues] = useState<Values>({});
  const pages = content.pages;
  const page = pages[Math.min(pageIndex, pages.length - 1)];
  const visible = visibleQuestions(content, answers);
  const onPage = page ? pageQuestionIds(page) : new Set<string>();
  const result = score(content, answers);

  const form = (
    <div className="ga-preview__form">
      {page ? (
        <>
          <h3 className="ga-preview__page">{page.title?.trim() || "Untitled page"}</h3>
          <p className="ga-forms-card__meta">{`Page ${pages.indexOf(page) + 1} of ${pages.length}`}</p>
          {(page.sections ?? []).map((s) => {
            const boxes = [s, ...(s.subsections ?? [])];
            return (
              <section key={s.id} className="ga-preview__section" aria-label={s.title?.trim() || "Untitled section"}>
                {boxes.map((box, i) => {
                  const qs = visible.filter((q) => onPage.has(q.id) && (box.questions ?? []).some((x) => x.id === q.id));
                  return (
                    <div key={box.id}>
                      {i === 0 ? <h4>{box.title?.trim() || "Untitled section"}</h4> : <h5>{box.title?.trim() || "Untitled sub-section"}</h5>}
                      {box.help ? <p className="ga-forms-card__meta">{box.help}</p> : null}
                      {qs.map((q) => (
                        <Field
                          key={q.id}
                          q={q}
                          answers={answers}
                          values={values}
                          setAnswer={(id, answer) => setAnswers((a) => ({ ...a, [id]: answer }))}
                          setValue={(id, value) => setValues((v) => ({ ...v, [id]: value }))}
                        />
                      ))}
                    </div>
                  );
                })}
              </section>
            );
          })}
        </>
      ) : (
        <p>This checklist has no pages.</p>
      )}
      <div className="ga-preview__foot">
        {content.scoring !== false && (
          <p className="ga-preview__score" role="status">{`Score ${result.score} of ${result.max}`}</p>
        )}
        <div className="ga-actions">
          <Button
            size="sm"
            variant="ghost"
            onClick={() => {
              setAnswers({});
              setValues({});
            }}
          >
            Clear answers
          </Button>
          {pages.length > 1 && (
            <>
              <Button size="sm" disabled={pageIndex === 0} onClick={() => setPageIndex((i) => i - 1)}>
                Previous page
              </Button>
              <Button size="sm" disabled={pageIndex >= pages.length - 1} onClick={() => setPageIndex((i) => i + 1)}>
                Next page
              </Button>
            </>
          )}
        </div>
      </div>
    </div>
  );

  return (
    <>
      <div className="ga-preview__bar">
        <p className="ga-forms-card__meta">Nothing you enter here is saved.</p>
        {/* A phone is already the size of the frame, so the choice hides there. */}
        <div className="ga-switch ga-preview__devices" role="group" aria-label="Preview size">
          {DEVICES.map((d) => (
            <button key={d.value} type="button" aria-pressed={device === d.value} onClick={() => setDevice(d.value)}>
              {d.label}
            </button>
          ))}
        </div>
      </div>
      {device === "phone" ? (
        <PhoneFrame label="Phone preview">{form}</PhoneFrame>
      ) : (
        <section aria-label="Full width preview">{form}</section>
      )}
    </>
  );
}
