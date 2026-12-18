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

export type SpinnerProps = { label?: string; size?: "sm" | "md" };

export function Spinner({ label = "Loading", size = "md" }: SpinnerProps) {
  return (
    <span className={cx("ga-spinner", `ga-spinner--${size}`)} role="status">
      <span className="ga-spinner__circle" aria-hidden="true" />
      <span className="ga-visually-hidden">{label}</span>
    </span>
  );
}
