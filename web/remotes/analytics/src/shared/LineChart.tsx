import type { ChartValue } from "@getaudits/ui-kit";
import { useId, useState } from "react";

/*
 * Line chart (007 plan A17; moved from the UI kit in 018 T1, since only analytics draws one). SVG
 * with the same numbers as a table. Colour is never the only signal: series also differ by dash
 * pattern and are named in a legend.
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
