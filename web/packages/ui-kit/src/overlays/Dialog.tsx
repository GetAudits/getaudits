import {
  useEffect,
  useId,
  useRef,
  type KeyboardEvent,
  type ReactNode,
  type RefObject,
} from "react";
import { createPortal } from "react-dom";
import { useOptionalDensity, useOptionalTheme } from "../theme/ThemeProvider";
import { cx, focusableIn } from "../util";

export type DialogProps = {
  open: boolean;
  title: string;
  onClose: () => void;
  children?: ReactNode;
  description?: ReactNode;
  footer?: ReactNode;
  /** Element to focus on open; defaults to the first focusable element in the body. */
  initialFocusRef?: RefObject<HTMLElement | null>;
  /** Escape, the close button and an overlay click are ignored while true. */
  dismissDisabled?: boolean;
  closeOnOverlayClick?: boolean;
  size?: "sm" | "md" | "lg";
  /** `end` opens it as a full height drawer on the far side, leaving the page in view beside it. */
  placement?: "center" | "end";
};

/**
 * Modal dialog: focus moves in on open, Tab and Shift+Tab stay inside, Escape closes, and focus
 * returns to the element that opened it.
 */
export function Dialog({
  open,
  title,
  onClose,
  children,
  description,
  footer,
  initialFocusRef,
  dismissDisabled = false,
  closeOnOverlayClick = false,
  size = "md",
  placement = "center",
}: DialogProps) {
  const theme = useOptionalTheme();
  const density = useOptionalDensity();
  const panelRef = useRef<HTMLDivElement>(null);
  const bodyRef = useRef<HTMLDivElement>(null);
  const titleId = useId();
  const descriptionId = useId();

  useEffect(() => {
    if (!open) return;
    const previous = document.activeElement as HTMLElement | null;
    const panel = panelRef.current;
    const first = bodyRef.current ? focusableIn(bodyRef.current)[0] : undefined;
    (initialFocusRef?.current ?? first ?? (panel ? focusableIn(panel)[0] : undefined) ?? panel)?.focus();
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = overflow;
      if (previous && previous.isConnected) previous.focus();
    };
    // Depends on `open` only: focus is set once per opening, later prop changes must not move it.
  }, [open]);

  if (!open) return null;

  function onKeyDown(e: KeyboardEvent<HTMLDivElement>): void {
    if (e.key === "Escape") {
      e.stopPropagation();
      if (!dismissDisabled) onClose();
      return;
    }
    if (e.key !== "Tab" || !panelRef.current) return;
    const items = focusableIn(panelRef.current);
    if (items.length === 0) {
      e.preventDefault();
      return;
    }
    const first = items[0]!;
    const last = items[items.length - 1]!;
    const active = document.activeElement;
    if (e.shiftKey && (active === first || active === panelRef.current)) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && active === last) {
      e.preventDefault();
      first.focus();
    }
  }

  return createPortal(
    <div className="ga-theme ga-portal" data-theme={theme} data-density={density === "compact" ? "compact" : undefined}>
      <div
        className={cx("ga-dialog__overlay", placement === "end" && "ga-dialog__overlay--end")}
        onMouseDown={(e) => {
          if (e.target === e.currentTarget && closeOnOverlayClick && !dismissDisabled) onClose();
        }}
      >
        <div
          ref={panelRef}
          role="dialog"
          aria-modal="true"
          aria-labelledby={titleId}
          aria-describedby={description ? descriptionId : undefined}
          tabIndex={-1}
          className={cx("ga-dialog", `ga-dialog--${size}`)}
          onKeyDown={onKeyDown}
        >
          <div className="ga-dialog__header">
            <h2 className="ga-dialog__title" id={titleId}>
              {title}
            </h2>
            <button
              type="button"
              className="ga-dialog__close"
              aria-label="Close"
              disabled={dismissDisabled}
              onClick={onClose}
            >
              <span aria-hidden="true">×</span>
            </button>
          </div>
          <div className="ga-dialog__body" ref={bodyRef}>
            {description ? (
              // Not a paragraph: some descriptions hold paragraphs of their own.
              <div className="ga-dialog__description" id={descriptionId}>
                {description}
              </div>
            ) : null}
            {children}
          </div>
          {footer ? <div className="ga-dialog__footer">{footer}</div> : null}
        </div>
      </div>
    </div>,
    document.body,
  );
}
