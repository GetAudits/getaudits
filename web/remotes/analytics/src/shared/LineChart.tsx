import type { ChartValue } from "@getaudits/ui-parts/charts";
import { useId, useState, type PointerEvent } from "react";

/*
 * Line chart (007 plan A17; moved from the UI kit in 018 T1, since only analytics draws one). SVG
 * with the same numbers as a table. Colour is never the only signal: series also differ by dash
 * pattern and are named in a legend. 023: gridlines, both axes, a dot per point, the last value
 * written at the end of a single line, and every value of a period on hover or tap.
 */

const NO_DATA = "No data";
const plain = (v: number) => String(v);

function shown(value: ChartValue, format: (v: number) => string): string {
  return value === null || Number.isNaN(value) ? NO_DATA : format(value);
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
  /** Fits the scale to the values instead of starting at zero: for scores, never for counts. */
  fit?: boolean;
  /** Top of the scale when fitting, for example 100 for a percentage. */
  max?: number;
  /** Hides the title when a heading beside the chart already says it. */
  titleHidden?: boolean;
  /** Offers the numbers as a table; off where the page has its own table view. */
  tableToggle?: boolean;
  /** Shown with the title instead of empty axes when no point has a value (016 FR-016-07). */
  emptyText?: string;
};

const DASHES = ["none", "8 4", "2 4", "10 4 2 4"];
/** Four colours and four dash patterns, paired so that up to 16 lines never look the same. */
const dashOf = (i: number) => DASHES[(i + Math.floor(i / DASHES.length)) % DASHES.length];
const W = 600;
const H = 200;
/** With more points than this only the lines are drawn: dots would run together. */
const MAX_DOTS = 24;
const AXIS_LABELS = 6;

/** Round steps from a little below the lowest value to a little above the highest. */
export function ticks(values: number[], fit: boolean, max?: number): number[] {
  const highest = Math.max(...values);
  let lo = Math.min(...values);
  let hi = highest;
  if (!fit) lo = Math.min(0, lo);
  if (hi === lo) {
    hi += 1;
    if (fit) lo -= 1;
  }
  const raw = (hi - lo) / 4;
  const power = 10 ** Math.floor(Math.log10(raw));
  const nice = [1, 2, 5, 10].find((n) => n * power >= raw) ?? 10;
  const step = values.every(Number.isInteger) ? Math.max(1, nice * power) : nice * power;
  let first = Math.floor(lo / step);
  if (fit && first < 0 && Math.min(...values) >= 0) first = 0;
  let last = Math.ceil(hi / step);
  if (max !== undefined && highest <= max) last = Math.min(last, Math.ceil(max / step));
  return Array.from({ length: last - first + 1 }, (_, i) => Number(((first + i) * step).toFixed(6)));
}

/** "Dec 2026" as "Dec" and "w/c 4 Jan 2027" as "4 Jan": the axis has little room. */
const short = (label: string) => label.replace(/^w\/c /, "").replace(/ \d{4}$/, "").replace("Sept", "Sep");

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
  fit = false,
  max,
  titleHidden = false,
  tableToggle = true,
  emptyText = "No data for this period.",
}: LineChartProps) {
  const [tableShown, setTableShown] = useState(false);
  const [at, setAt] = useState<number | null>(null);
  const titleClass = titleHidden ? "ga-visually-hidden" : "ga-chart__title";
  const captionId = useId();
  const values = series.flatMap((s) => s.points.filter((p): p is number => p !== null && !Number.isNaN(p)));
  if (values.length === 0) {
    return (
      <figure className="ga-chart ga-line-chart">
        <figcaption className={titleClass}>{title}</figcaption>
        <p className="ga-chart__empty">{emptyText}</p>
      </figure>
    );
  }
  const steps = ticks(values, fit, max);
  const lo = steps[0]!;
  const hi = steps[steps.length - 1]!;
  const y = (v: number) => H - ((v - lo) / (hi - lo)) * H;
  const x = (i: number) => (labels.length > 1 ? (i / (labels.length - 1)) * W : W / 2);
  const left = (i: number) => `${(x(i) / W) * 100}%`;
  const top = (v: number) => `${(y(v) / H) * 100}%`;
  const every = Math.ceil(labels.length / AXIS_LABELS);
  const only = series.length === 1 ? series[0] : undefined;
  // The last value of each line is written at its end when the lines finish well apart.
  const ends = series.flatMap((s) => {
    const v = s.points[labels.length - 1];
    return v === null || v === undefined || Number.isNaN(v) ? [] : [{ name: s.name, value: v }];
  });
  const heights = ends.map((e) => y(e.value)).sort((a, b) => a - b);
  const apart = ends.length <= DASHES.length && heights.every((h, i) => i === 0 || h - heights[i - 1]! >= H * 0.09);
  const written = apart ? ends : [];

  /** The period nearest the pointer. */
  function point(event: PointerEvent<HTMLDivElement>) {
    const box = event.currentTarget.getBoundingClientRect();
    if (!box.width) return;
    const share = (event.clientX - box.left) / box.width;
    setAt(Math.max(0, Math.min(labels.length - 1, Math.round(share * (labels.length - 1)))));
  }

  return (
    <div className="ga-chart ga-line-chart">
      <figure className="ga-chart__figure" aria-labelledby={captionId}>
        <figcaption id={captionId} className={titleClass}>
          {title}
        </figcaption>
        <div className={!written.length ? "an-line" : only ? "an-line an-line--end" : "an-line an-line--names"} aria-hidden="true">
          <div className="an-line__plot" onPointerMove={point} onPointerDown={point} onPointerLeave={() => setAt(null)} onPointerCancel={() => setAt(null)}>
            {steps.map((v) => (
              <span key={v} className="an-line__tick" style={{ top: top(v) }}>
                <span>{format(v)}</span>
              </span>
            ))}
            <svg className="ga-line-chart__svg" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" focusable="false">
              {series.map((s, i) => (
                <path
                  key={s.name}
                  className={`ga-line ga-line--${i % DASHES.length}`}
                  d={linePath(s.points, x, y)}
                  fill="none"
                  strokeDasharray={dashOf(i)}
                />
              ))}
            </svg>
            {at === null ? null : <span className="an-line__cursor" style={{ left: left(at) }} />}
            {labels.length > MAX_DOTS
              ? null
              : series.flatMap((s, k) =>
                  s.points.map((p, i) =>
                    p === null || Number.isNaN(p) ? null : (
                      <span
                        key={`${s.name}-${i}`}
                        className={`an-line__dot an-line__dot--${k % DASHES.length}`}
                        style={{ left: left(i), top: top(p) }}
                      />
                    ),
                  ),
                )}
            {written.map((e) => (
              <strong key={e.name} className="an-line__end" style={{ top: top(e.value) }}>
                {only ? null : <span>{e.name}</span>} {format(e.value)}
              </strong>
            ))}
            {at === null ? null : (
              <span className={at > (labels.length - 1) / 2 ? "an-line__tip an-line__tip--before" : "an-line__tip"} style={{ left: left(at) }}>
                <span>{labels[at]}</span>
                {series.map((s) => (
                  <span key={s.name}>
                    {only ? null : `${s.name} `}
                    <strong>{shown(s.points[at] ?? null, format)}</strong>
                  </span>
                ))}
              </span>
            )}
          </div>
          <div className="an-line__labels">
            {labels.map((label, i) =>
              (labels.length - 1 - i) % every === 0 ? (
                <span key={label} style={{ left: left(i) }}>
                  {short(label)}
                </span>
              ) : null,
            )}
          </div>
        </div>
        {only ? null : (
          <ul className="ga-chart__legend">
            {series.map((s, i) => (
              <li key={s.name}>
                <svg width="28" height="8" aria-hidden="true" focusable="false">
                  <path
                    className={`ga-line ga-line--${i % DASHES.length}`}
                    d="M0 4 L28 4"
                    strokeDasharray={dashOf(i)}
                  />
                </svg>
                {s.name}
              </li>
            ))}
          </ul>
        )}
      </figure>
      {tableToggle ? (
        <button
          type="button"
          className="ga-button ga-button--ghost ga-button--sm ga-chart__toggle"
          onClick={() => setTableShown((v) => !v)}
        >
          {tableShown ? "Hide table" : "Show table"}
        </button>
      ) : null}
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
