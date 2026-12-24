import type { ComponentProps } from "react";
import { cx } from "../util";

export type ButtonVariant = "primary" | "secondary" | "danger" | "ghost";

export type ButtonProps = ComponentProps<"button"> & {
  variant?: ButtonVariant;
  size?: "sm" | "md";
  /** Shows a busy indicator and blocks clicks while an action runs. */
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
  ...rest
}: ButtonProps) {
  const look = variant ?? (type === "submit" ? "primary" : "secondary");
  return (
    <button
      {...rest}
      type={type}
      className={cx("ga-button", `ga-button--${look}`, `ga-button--${size}`, className)}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
    >
      {loading ? <span className="ga-button__spinner" aria-hidden="true" /> : null}
      {children}
    </button>
  );
}
