import type { ReactNode } from "react";

export type BarItem = {
  id: string;
  label: string;
  /** Muted words after the label, for example the checklist's name. */
  note?: ReactNode;
  /** The figure as people read it. */
  text: string;
  /** The bar's length, 0 to 100; null draws none. */
  share: number | null;
  /** Draws the bar in the fail colour; the figure says the same in numbers. */
  low?: boolean;
};

/** Names with a figure and a thin bar under them (023): one row per item, readable as text. */
export function BarList({ label, items }: { label: string; items: BarItem[] }) {
  return (
    <ul className="an-bars" aria-label={label}>
      {items.map((item) => (
        <li key={item.id}>
          <span className="an-bars__name">
            {item.label}
            {item.note ? <span className="an-bars__note"> {item.note}</span> : null}
          </span>
          <strong className="an-bars__text">{item.text}</strong>
          <span className="an-bars__track" aria-hidden="true">
            <span
              className={item.low ? "an-bars__fill an-bars__fill--low" : "an-bars__fill"}
              style={{ width: `${Math.max(0, Math.min(100, item.share ?? 0))}%` }}
            />
          </span>
        </li>
      ))}
    </ul>
  );
}
