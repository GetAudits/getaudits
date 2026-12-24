import type { ReactNode } from "react";
import { cx } from "../util";
import { AuditStrip } from "./AuditStrip";

export type ScoreProps = {
  /** The score as a percentage, 0 to 100; null when the audit is not scored. */
  value: number | null | undefined;
  /** One audit's marks; drawn as its strip. Without them a scored figure gets a plain bar. */
  marks?: string | null;
  /** Index of the question in hand on the run screen. */
  current?: number | null;
  /** sm sits in a table cell, md in a details list, lg heads a report. */
  size?: "sm" | "md" | "lg";
  /** Shown after the figure, for example "2 of 3" or the rating. */
  detail?: ReactNode;
  /** Words for a missing score. */
  emptyText?: string;
  /** Words only, where the strip is drawn on its own. */
  plain?: boolean;
};

/** The figure every screen shows for a score: whole numbers as they are, otherwise one decimal. */
export function scoreFigure(value: number): string {
  return `${Number.isInteger(value) ? value : value.toFixed(1)}%`;
}

/** An average drawn as a bar, for places that already write the figure. Decoration only. */
export function ScoreBar({ value }: { value: number }) {
  return (
    <span className="ga-score__bar" aria-hidden="true">
      <span className="ga-score__fill" style={{ inlineSize: `${Math.min(Math.max(value, 0), 100)}%` }} />
    </span>
  );
}

/**
 * A score shown the same way everywhere (014 FR-014-08, redrawn in 023): the figure as text, an
 * optional detail, then the audit's strip for one audit or a bar for an average of many.
 */
export function Score({ value, marks, current, size = "md", detail, emptyText = "Not scored", plain = false }: ScoreProps) {
  const scored = typeof value === "number" && Number.isFinite(value);
  return (
    <span className={cx("ga-score", `ga-score--${size}`, !scored && "ga-score--empty")}>
      <span className="ga-score__words">
        <span className="ga-score__figure">{scored ? scoreFigure(value) : emptyText}</span>
        {detail ? <span className="ga-score__detail">{detail}</span> : null}
      </span>
      {plain ? null : marks ? (
        <AuditStrip marks={marks} current={current} size={size} />
      ) : scored ? (
        <ScoreBar value={value} />
      ) : null}
    </span>
  );
}
