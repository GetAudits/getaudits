import type { ComponentProps } from "react";
import { cx } from "../util";
import { FieldShell, describedBy, useFieldIds, type FieldBaseProps } from "./Field";

type Managed = "id" | "aria-describedby" | "aria-invalid" | "required";

export type TextFieldProps = Omit<ComponentProps<"input">, Managed> & FieldBaseProps;

export function TextField({ label, hint, error, required, id, className, ...rest }: TextFieldProps) {
  const ids = useFieldIds(id);
  return (
    <FieldShell ids={ids} label={label} hint={hint} error={error} required={required}>
      <input
        type="text"
        {...rest}
        id={ids.inputId}
        className={cx("ga-input", className)}
        required={required}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(ids, hint, error)}
      />
    </FieldShell>
  );
}

export type TextAreaProps = Omit<ComponentProps<"textarea">, Managed> & FieldBaseProps;

export function TextArea({ label, hint, error, required, id, className, ...rest }: TextAreaProps) {
  const ids = useFieldIds(id);
  return (
    <FieldShell ids={ids} label={label} hint={hint} error={error} required={required}>
      <textarea
        rows={4}
        {...rest}
        id={ids.inputId}
        className={cx("ga-input", "ga-textarea", className)}
        required={required}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(ids, hint, error)}
      />
    </FieldShell>
  );
}

export type SelectOption = { value: string; label: string; disabled?: boolean };

export type SelectFieldProps = Omit<ComponentProps<"select">, Managed | "children"> &
  FieldBaseProps & {
    options: SelectOption[];
    /** Shown as an empty first option, for example "Choose a time zone". */
    placeholder?: string;
  };

export function SelectField({
  label,
  hint,
  error,
  required,
  id,
  className,
  options,
  placeholder,
  hideLabel,
  ...rest
}: SelectFieldProps) {
  const ids = useFieldIds(id);
  return (
    <FieldShell ids={ids} label={label} hint={hint} error={error} required={required} hideLabel={hideLabel}>
      <select
        {...rest}
        id={ids.inputId}
        className={cx("ga-input", "ga-select", className)}
        required={required}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(ids, hint, error)}
      >
        {placeholder !== undefined ? <option value="">{placeholder}</option> : null}
        {options.map((o) => (
          <option key={o.value} value={o.value} disabled={o.disabled}>
            {o.label}
          </option>
        ))}
      </select>
    </FieldShell>
  );
}
