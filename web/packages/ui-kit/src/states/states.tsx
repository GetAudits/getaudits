import type { ReactNode } from "react";
import { Button } from "../forms/Button";
import { cx } from "../util";

export type ErrorPanelProps = {
  title?: string;
  message?: ReactNode;
  /** Machine code from the API error shape, for example `out_of_scope`. */
  code?: string;
  onRetry?: () => void;
  retryLabel?: string;
};

export function ErrorPanel({
  title = "Something went wrong",
  message,
  code,
  onRetry,
  retryLabel = "Try again",
}: ErrorPanelProps) {
  return (
    <div className="ga-error-panel" role="alert">
      <p className="ga-error-panel__title">{title}</p>
      {message ? <p className="ga-error-panel__message">{message}</p> : null}
      {code ? <p className="ga-error-panel__code">Code: {code}</p> : null}
      {onRetry ? <Button onClick={onRetry}>{retryLabel}</Button> : null}
    </div>
  );
}

export type EmptyStateProps = { title: string; description?: ReactNode; action?: ReactNode };

export function EmptyState({ title, description, action }: EmptyStateProps) {
  return (
    <div className="ga-empty-state">
      <p className="ga-empty-state__title">{title}</p>
      {description ? <p className="ga-empty-state__description">{description}</p> : null}
      {action ? <div className="ga-empty-state__action">{action}</div> : null}
    </div>
  );
}

export type SkeletonProps = {
  /** Read out while loading, for example "Loading audits". */
  label?: string;
  /** lines: a title and paragraph; table: rows of cells; inline: one short bar in running text. */
  shape?: "lines" | "table" | "inline";
  /** Rows for the table shape, or lines for the lines shape. */
  rows?: number;
  /** Cells per row for the table shape. */
  columns?: number;
};

/**
 * A loading state shaped like what is coming (014, FR-014-10): grey bars in the place of a title
 * and text, or of table rows. It is a status region with its label for assistive technology;
 * the shimmer stops under reduced motion.
 */
export function Skeleton({ label = "Loading", shape = "lines", rows, columns = 4 }: SkeletonProps) {
  if (shape === "inline") {
    return (
      <span className="ga-skeleton ga-skeleton--inline" role="status">
        <span className="ga-skeleton__bar" aria-hidden="true" />
        <span className="ga-visually-hidden">{label}</span>
      </span>
    );
  }
  const count = rows ?? (shape === "table" ? 5 : 3);
  return (
    <div className={cx("ga-skeleton", `ga-skeleton--${shape}`)} role="status" aria-busy="true">
      <span className="ga-visually-hidden">{label}</span>
      {shape === "table" ? (
        Array.from({ length: count }, (_, r) => (
          <div key={r} className="ga-skeleton__row" aria-hidden="true">
            {Array.from({ length: columns }, (_, c) => (
              <span key={c} className="ga-skeleton__bar" />
            ))}
          </div>
        ))
      ) : (
        <>
          <span className="ga-skeleton__bar ga-skeleton__bar--title" aria-hidden="true" />
          {Array.from({ length: count }, (_, i) => (
            <span key={i} className="ga-skeleton__bar" aria-hidden="true" />
          ))}
        </>
      )}
    </div>
  );
}

export type SpinnerProps = { label?: string; size?: "sm" | "md" };

/**
 * The loading state callers have always used. Since 014 it draws a skeleton instead of a
 * spinning ring: md as a title and lines, sm as a short bar in running text.
 */
export function Spinner({ label = "Loading", size = "md" }: SpinnerProps) {
  return <Skeleton label={label} shape={size === "sm" ? "inline" : "lines"} />;
}
