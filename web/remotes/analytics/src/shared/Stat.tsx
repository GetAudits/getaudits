import { useId, type ReactNode } from "react";
import { Instrument } from "@getaudits/ui-kit";

export type StatProps = {
  label: string;
  /** The figure, shown large in the display face. */
  value: ReactNode;
  /** One line against an earlier period, for example "+2.5 points on the 30 days before". */
  change?: string;
  /** A score from 0 to 100: draws a small Instrument ring beside the figure. */
  score?: number | null;
};

/** A figure tile (016 FR-016-05; moved here from the kit in 018, as only analytics shows figures): a label, a large figure, an optional change line and ring. */
export function Stat({ label, value, change, score }: StatProps) {
  const labelId = useId();
  return (
    <div className="an-stat" role="group" aria-labelledby={labelId}>
      <p id={labelId} className="an-stat__label">
        {label}
      </p>
      <div className="an-stat__body">
        <p className="an-stat__value">{value}</p>
        {score !== undefined ? <Instrument value={score} size="sm" /> : null}
      </div>
      {change ? <p className="an-stat__change">{change}</p> : null}
    </div>
  );
}
