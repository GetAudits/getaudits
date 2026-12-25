import { pct } from "./format";

/** A percentage in a table cell with a short bar beside it (023); the text carries the value. */
export function Meter({ value, low = false }: { value: number | null | undefined; low?: boolean }) {
  if (value === null || value === undefined) return <>{pct(value)}</>;
  return (
    <span className="an-meter">
      <span className="an-bars__track" aria-hidden="true">
        <span
          className={low ? "an-bars__fill an-bars__fill--low" : "an-bars__fill"}
          style={{ width: `${Math.max(0, Math.min(100, value))}%` }}
        />
      </span>
      <span className="an-meter__text">{pct(value)}</span>
    </span>
  );
}
