/** One line of figures across the top of a page; a later figure's note says what it counts. */
export function Figures({ items }: { items: { label: string; value: string | number; note?: string }[] }) {
  return (
    <dl className="sp-figures">
      {items.map((f) => (
        <div key={f.label}>
          <dt>{f.label}</dt>
          <dd>
            <strong>{f.value}</strong>
            {f.note ? <span>{f.note}</span> : null}
          </dd>
        </div>
      ))}
    </dl>
  );
}
