import { useId, type KeyboardEvent, type ReactNode } from "react";
import { cx } from "../util";

export type SidePanelProps = {
  title: string;
  children?: ReactNode;
  /** Shows a close button and closes on Escape from inside the panel. */
  onClose?: () => void;
  open?: boolean;
  footer?: ReactNode;
  side?: "start" | "end";
  className?: string;
  /** Shown as a sheet over the page (a phone): a modal dialog, not a side region. */
  modal?: boolean;
};

/**
 * A non-modal panel beside the main content (for example the builder's settings). It is a labelled
 * complementary region; the page behind stays usable, so focus is not trapped.
 */
export function SidePanel({
  title,
  children,
  onClose,
  open = true,
  footer,
  side = "end",
  className,
  modal,
}: SidePanelProps) {
  const titleId = useId();
  if (!open) return null;
  const onKeyDown = (event: KeyboardEvent<HTMLElement>) => {
    if (event.key === "Escape" && onClose) {
      event.stopPropagation();
      onClose();
    }
  };
  return (
    <aside
      className={cx("ga-side-panel", `ga-side-panel--${side}`, className)}
      aria-labelledby={titleId}
      role={modal ? "dialog" : undefined}
      aria-modal={modal || undefined}
      onKeyDown={onKeyDown}
    >
      <header className="ga-side-panel__header">
        <h2 id={titleId} className="ga-side-panel__title">
          {title}
        </h2>
        {onClose && (
          <button
            type="button"
            className="ga-side-panel__close"
            aria-label={`Close ${title}`}
            onClick={onClose}
          >
            <span aria-hidden="true">×</span>
          </button>
        )}
      </header>
      <div className="ga-side-panel__body">{children}</div>
      {footer && <footer className="ga-side-panel__footer">{footer}</footer>}
    </aside>
  );
}
