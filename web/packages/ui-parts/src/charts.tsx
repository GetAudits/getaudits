import "./charts.css";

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
