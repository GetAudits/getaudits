import type { ComponentProps } from "react";
import { cx } from "../util";
import { FieldMessages, RequiredMark, describedBy, useFieldIds, type FieldBaseProps } from "./Field";

export type CheckboxProps = Omit<
  ComponentProps<"input">,
  "id" | "type" | "aria-describedby" | "aria-invalid" | "required"
> &
  FieldBaseProps;

export function Checkbox({ label, hint, error, required, id, className, ...rest }: CheckboxProps) {
  const ids = useFieldIds(id);
  return (
    <div className="ga-field ga-field--check">
      <div className="ga-check">
        <input
          {...rest}
          type="checkbox"
          id={ids.inputId}
          className={cx("ga-check__input", className)}
          required={required}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy(ids, hint, error)}
        />
        <label className="ga-check__label" htmlFor={ids.inputId}>
          {label}
          <RequiredMark required={required} />
        </label>
      </div>
      <FieldMessages ids={ids} hint={hint} error={error} />
    </div>
  );
}
