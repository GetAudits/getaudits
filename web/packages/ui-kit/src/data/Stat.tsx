import { useId, type ReactNode } from "react";
import { Instrument } from "./Instrument";

export type StatProps = {
  label: string;
  /** The figure, shown large in the display face. */
  value: ReactNode;
  /** One line against an earlier period, for example "+2.5 points on the 30 days before". */
  change?: string;
  /** A score from 0 to 100: draws a small Instrument ring beside the figure. */
  score?: number | null;
};

/** A figure tile (016 FR-016-05): a label, a large figure, an optional change line and ring. */
export function Stat({ label, value, change, score }: StatProps) {
  const labelId = useId();
  return (
    <div className="ga-stat" role="group" aria-labelledby={labelId}>
      <p id={labelId} className="ga-stat__label">
        {label}
      </p>
      <div className="ga-stat__body">
        <p className="ga-stat__value">{value}</p>
        {score !== undefined ? <Instrument value={score} size="sm" /> : null}
      </div>
      {change ? <p className="ga-stat__change">{change}</p> : null}
    </div>
  );
}
