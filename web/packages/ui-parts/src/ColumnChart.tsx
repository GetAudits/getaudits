import "./columnChart.css";

export type ColumnDatum = { label: string; short: string; value: number };

/** Counts per period as columns with the count on top (023). Each item reads "Dec 2026: 28". */
export function ColumnChart({ title, data, emptyText }: { title: string; data: ColumnDatum[]; emptyText: string }) {
  const top = Math.max(0, ...data.map((d) => d.value));
  if (top === 0) return <p className="ga-chart__empty">{emptyText}</p>;
  return (
    <ol className="ga-columns" aria-label={title}>
      {data.map((d) => (
        <li key={d.label} title={`${d.label}: ${d.value}`}>
          <span className="ga-visually-hidden">
            {d.label}: {d.value}
          </span>
          <span className="ga-columns__plot" aria-hidden="true">
            <strong>{d.value}</strong>
            <span className="ga-columns__bar" style={{ height: `${(d.value / top) * 100}%` }} />
          </span>
          <span className="ga-columns__label" aria-hidden="true">
            {d.short}
          </span>
        </li>
      ))}
    </ol>
  );
}
