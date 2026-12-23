import type { ReactNode } from "react";
import { cx } from "../util";

export type InstrumentProps = {
  /** The score as a percentage, 0 to 100; null when the audit is not scored. */
  value: number | null | undefined;
  /** sm sits in a table cell, md in a details list, lg heads a report. */
  size?: "sm" | "md" | "lg";
  /** Shown after the figure, for example "2 of 3" or the rating. */
  detail?: ReactNode;
  /** Words for a missing score. */
  emptyText?: string;
};

const RING: Record<NonNullable<InstrumentProps["size"]>, { box: number; stroke: number }> = {
  sm: { box: 20, stroke: 3 },
  md: { box: 64, stroke: 4 },
  lg: { box: 96, stroke: 6 },
};

/** The figure every screen shows for a score: whole numbers as they are, otherwise one decimal. */
export function scoreFigure(value: number): string {
  return `${Number.isInteger(value) ? value : value.toFixed(1)}%`;
}

/**
 * A score shown the same way everywhere (014, FR-014-08): a ring filled to the score in the
 * accent colour, the figure in the display serif with tabular figures, and an optional detail.
 * The figure is text, so it is read as written; the ring is decoration.
 */
export function Instrument({ value, size = "md", detail, emptyText = "Not scored" }: InstrumentProps) {
  const { box, stroke } = RING[size];
  const r = (box - stroke) / 2;
  const length = 2 * Math.PI * r;
  const scored = typeof value === "number" && Number.isFinite(value);
  const share = scored ? Math.min(Math.max(value, 0), 100) / 100 : 0;
  return (
    <span className={cx("ga-instrument", `ga-instrument--${size}`, !scored && "ga-instrument--empty")}>
      <span className="ga-instrument__dial">
        <svg className="ga-instrument__ring" width={box} height={box} viewBox={`0 0 ${box} ${box}`} aria-hidden="true" focusable="false">
          <circle className="ga-instrument__track" cx={box / 2} cy={box / 2} r={r} strokeWidth={stroke} />
          {share > 0 ? (
            <circle
              className="ga-instrument__value"
              cx={box / 2}
              cy={box / 2}
              r={r}
              strokeWidth={stroke}
              strokeDasharray={`${length * share} ${length}`}
              transform={`rotate(-90 ${box / 2} ${box / 2})`}
            />
          ) : null}
        </svg>
        <span className="ga-instrument__figure">{scored ? scoreFigure(value) : emptyText}</span>
      </span>
      {detail ? <span className="ga-instrument__detail">{detail}</span> : null}
    </span>
  );
}
