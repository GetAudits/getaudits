import { useId, type ChangeEvent } from "react";

/* Two date inputs with range checks (007; moved from the UI kit in 018 T1, analytics only). */

export type DateRange = { from: string; to: string };

export type DateRangeFieldProps = DateRange & {
  label: string;
  onChange: (range: DateRange) => void;
  /** The longest range allowed, in days, counting both ends. */
  maxDays?: number;
};

function days(from: string, to: string): number {
  return Math.round((Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)) / 86400000);
}

export function DateRangeField({ label, from, to, onChange, maxDays }: DateRangeFieldProps) {
  const base = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const errorId = `ga-range-${base}-error`;
  let error: string | null = null;
  if (from && to) {
    const span = days(from, to);
    if (span < 0) error = "The end date is before the start date.";
    else if (maxDays !== undefined && span + 1 > maxDays) error = `Choose at most ${maxDays} days.`;
  }
  const edit = (key: keyof DateRange) => (e: ChangeEvent<HTMLInputElement>) =>
    onChange({ from, to, [key]: e.target.value });
  return (
    <fieldset className="ga-field ga-date-range" aria-describedby={error ? errorId : undefined}>
      <legend className="ga-field__label">{label}</legend>
      <div className="ga-date-range__inputs">
        <label className="ga-date-range__part">
          From
          <input className="ga-input" type="date" value={from} onChange={edit("from")} />
        </label>
        <label className="ga-date-range__part">
          To
          <input
            className="ga-input"
            type="date"
            value={to}
            onChange={edit("to")}
            aria-invalid={error ? true : undefined}
            aria-describedby={error ? errorId : undefined}
          />
        </label>
      </div>
      {error ? (
        <p id={errorId} className="ga-field__error" role="alert">
          {error}
        </p>
      ) : null}
    </fieldset>
  );
}
