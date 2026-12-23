import { useId, useState, type ChangeEvent } from "react";

/*
 * Charts (007 plan A17; BR-007-07). No chart package: bars are a table with the bar drawn in
 * the value cell, lines and sparklines are SVG with the same numbers as a table or as text.
 * Colour is never the only signal: series also differ by dash pattern and are named in a legend.
 */

export type ChartValue = number | null;
export type BarDatum = { id?: string; label: string; value: ChartValue };

const NO_DATA = "No data";
const plain = (v: number) => String(v);

function shown(value: ChartValue, format: (v: number) => string): string {
  return value === null || Number.isNaN(value) ? NO_DATA : format(value);
}

export type BarChartProps = {
  title: string;
  /** Header of the label column, for example "Site". */
  labelHeader: string;
  /** Header of the value column, for example "Average %". */
  valueLabel: string;
  data: BarDatum[];
  /** Top of the scale; the largest value when not given. */
  max?: number;
  format?: (value: number) => string;
  /** Makes each bar a button; the chosen bar has `aria-pressed`. */
  onSelect?: (datum: BarDatum) => void;
  selectedId?: string;
  /** The line shown when there is nothing to draw (016 FR-016-07). */
  emptyText?: string;
};

export function BarChart({
  title,
  labelHeader,
  valueLabel,
  data,
  max,
  format = plain,
  onSelect,
  selectedId,
  emptyText = "No data for this period.",
}: BarChartProps) {
  if (data.length === 0) {
    return (
      <figure className="ga-chart">
        <figcaption className="ga-chart__title">{title}</figcaption>
        <p className="ga-chart__empty">{emptyText}</p>
      </figure>
    );
  }
  const top = max ?? Math.max(0, ...data.map((d) => d.value ?? 0));
  const width = (v: ChartValue) =>
    v === null || top <= 0 ? 0 : Math.round((Math.max(0, Math.min(v, top)) / top) * 1000) / 10;
  return (
    <table className="ga-chart ga-bar-chart">
      <caption className="ga-chart__title">{title}</caption>
      <thead>
        <tr>
          <th scope="col">{labelHeader}</th>
          <th scope="col">{valueLabel}</th>
        </tr>
      </thead>
      <tbody>
        {data.map((d, i) => {
          const text = shown(d.value, format);
          const key = d.id ?? `${d.label}-${i}`;
          return (
            <tr key={key}>
              <th scope="row" className="ga-bar__label">
                {onSelect && d.id !== undefined ? (
                  <button
                    type="button"
                    className="ga-bar__button"
                    aria-pressed={selectedId !== undefined && d.id === selectedId}
                    onClick={() => onSelect(d)}
                  >
                    {d.label}
                    <span className="ga-visually-hidden">, {text}</span>
                  </button>
                ) : (
                  d.label
                )}
              </th>
              <td className="ga-bar__value">
                <span className="ga-bar__track" aria-hidden="true">
                  <span className="ga-bar__fill" style={{ width: `${width(d.value)}%` }} />
                </span>
                <span className="ga-bar__number">{text}</span>
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

export type LineSeries = { name: string; points: ChartValue[] };

export type LineChartProps = {
  title: string;
  /** One label per point, for example the week or month. */
  labels: string[];
  series: LineSeries[];
  /** Header of the label column of the table. */
  periodHeader?: string;
  format?: (value: number) => string;
  /** Shown with the title instead of empty axes when no point has a value (016 FR-016-07). */
  emptyText?: string;
};

const DASHES = ["none", "8 4", "2 4", "10 4 2 4"];
const W = 600;
const H = 200;
const PAD = 12;

function scale(values: number[]): (v: number) => number {
  const lo = Math.min(0, ...values);
  const hi = Math.max(lo + 1, ...values);
  return (v) => H - PAD - ((v - lo) / (hi - lo)) * (H - 2 * PAD);
}

function linePath(points: ChartValue[], x: (i: number) => number, y: (v: number) => number) {
  let d = "";
  let open = false;
  points.forEach((p, i) => {
    if (p === null || Number.isNaN(p)) {
      open = false;
      return;
    }
    d += `${open ? "L" : "M"}${x(i).toFixed(1)} ${y(p).toFixed(1)} `;
    open = true;
  });
  return d.trim();
}

export function LineChart({
  title,
  labels,
  series,
  periodHeader = "Period",
  format = plain,
  emptyText = "No data for this period.",
}: LineChartProps) {
  const [tableShown, setTableShown] = useState(false);
  const captionId = useId();
  const values = series.flatMap((s) => s.points.filter((p): p is number => p !== null && !Number.isNaN(p)));
  if (values.length === 0) {
    return (
      <figure className="ga-chart ga-line-chart">
        <figcaption className="ga-chart__title">{title}</figcaption>
        <p className="ga-chart__empty">{emptyText}</p>
      </figure>
    );
  }
  const y = scale(values);
  const step = labels.length > 1 ? (W - 2 * PAD) / (labels.length - 1) : 0;
  const x = (i: number) => PAD + i * step;
  return (
    <div className="ga-chart ga-line-chart">
      <figure className="ga-chart__figure" aria-labelledby={captionId}>
        <figcaption id={captionId} className="ga-chart__title">
          {title}
        </figcaption>
        <svg
          className="ga-line-chart__svg"
          viewBox={`0 0 ${W} ${H}`}
          preserveAspectRatio="none"
          aria-hidden="true"
          focusable="false"
        >
          {series.map((s, i) => (
            <path
              key={s.name}
              className={`ga-line ga-line--${i % DASHES.length}`}
              d={linePath(s.points, x, y)}
              fill="none"
              strokeDasharray={DASHES[i % DASHES.length]}
            />
          ))}
        </svg>
        <ul className="ga-chart__legend">
          {series.map((s, i) => (
            <li key={s.name}>
              <svg width="28" height="8" aria-hidden="true" focusable="false">
                <path
                  className={`ga-line ga-line--${i % DASHES.length}`}
                  d="M0 4 L28 4"
                  strokeDasharray={DASHES[i % DASHES.length]}
                />
              </svg>
              {s.name}
            </li>
          ))}
        </ul>
      </figure>
      <button
        type="button"
        className="ga-button ga-button--ghost ga-button--sm ga-chart__toggle"
        onClick={() => setTableShown((v) => !v)}
      >
        {tableShown ? "Hide table" : "Show table"}
      </button>
      <div className={tableShown ? "ga-chart__table" : "ga-visually-hidden"}>
        <table>
          <caption>{title}</caption>
          <thead>
            <tr>
              <th scope="col">{periodHeader}</th>
              {series.map((s) => (
                <th scope="col" key={s.name}>
                  {s.name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {labels.map((label, i) => (
              <tr key={label}>
                <th scope="row">{label}</th>
                {series.map((s) => (
                  <td key={s.name}>{shown(s.points[i] ?? null, format)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export type SparklineProps = {
  /** Read with the numbers, for example "Score, last 8 weeks". */
  label: string;
  values: ChartValue[];
  format?: (value: number) => string;
};

export function Sparkline({ label, values, format = plain }: SparklineProps) {
  const known = values.filter((v): v is number => v !== null && !Number.isNaN(v));
  const first = known[0];
  const last = known[known.length - 1];
  const summary =
    first !== undefined && last !== undefined
      ? `${label}: from ${format(first)} to ${format(last)}, lowest ${format(
          Math.min(...known),
        )}, highest ${format(Math.max(...known))}`
      : `${label}: no data`;
  const w = 80;
  const h = 20;
  const lo = Math.min(...known, 0);
  const hi = Math.max(lo + 1, ...known);
  const step = values.length > 1 ? w / (values.length - 1) : 0;
  const d = linePath(
    values,
    (i) => i * step,
    (v) => h - 2 - ((v - lo) / (hi - lo)) * (h - 4),
  );
  return (
    <span className="ga-sparkline">
      <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} aria-hidden="true" focusable="false">
        <path className="ga-line ga-line--0" d={d} fill="none" />
      </svg>
      <span className="ga-visually-hidden">{summary}</span>
    </span>
  );
}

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
