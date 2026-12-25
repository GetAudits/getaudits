import type { ComponentProps, MouseEvent } from "react";
import { cx } from "../util";

export type ButtonVariant = "primary" | "secondary" | "danger" | "ghost";

export type ButtonProps = ComponentProps<"button"> & {
  variant?: ButtonVariant;
  size?: "sm" | "md";
  /** Shows a busy indicator and ignores clicks while an action runs. The button is not `disabled`
   * then: a browser takes the focus off a disabled button, and the keyboard loses its place. */
  loading?: boolean;
};

/** A button that defaults to `type="button"` so it never submits a form by accident. A form's submit button is
 * the primary one unless told otherwise (023). */
export function Button({
  variant,
  size = "md",
  loading = false,
  disabled,
  className,
  children,
  type = "button",
  onClick,
  ...rest
}: ButtonProps) {
  const look = variant ?? (type === "submit" ? "primary" : "secondary");
  return (
    <button
      {...rest}
      type={type}
      className={cx("ga-button", `ga-button--${look}`, `ga-button--${size}`, className)}
      disabled={disabled}
      aria-disabled={loading || rest["aria-disabled"]}
      aria-busy={loading || undefined}
      // Pressing Enter in a field also arrives here, as a click on the form's submit button.
      onClick={loading ? (e: MouseEvent) => e.preventDefault() : onClick}
    >
      {loading ? <span className="ga-button__spinner" aria-hidden="true" /> : null}
      {children}
    </button>
  );
}
