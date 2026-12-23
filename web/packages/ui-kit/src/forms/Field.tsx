import { useId, type ReactNode } from "react";

export type FieldBaseProps = {
  label: string;
  /** Help text shown under the control and read with it. */
  hint?: ReactNode;
  /** Error text; marks the control invalid and is read with it. */
  error?: ReactNode;
  required?: boolean;
  id?: string;
  /** Keeps the label as the accessible name without showing it, for a control whose purpose
   * is plain from where it sits, such as the header's company switcher (016 FR-016-02). */
  hideLabel?: boolean;
};

export type FieldIds = { inputId: string; hintId: string; errorId: string };

export function useFieldIds(id?: string): FieldIds {
  const auto = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const base = id ?? `ga-field-${auto}`;
  return { inputId: base, hintId: `${base}-hint`, errorId: `${base}-error` };
}

/** The `aria-describedby` value: hint first, then error. */
export function describedBy(ids: FieldIds, hint: ReactNode, error: ReactNode): string | undefined {
  const parts = [hint ? ids.hintId : null, error ? ids.errorId : null].filter(Boolean);
  return parts.length ? parts.join(" ") : undefined;
}

export function RequiredMark({ required }: { required?: boolean }) {
  return required ? <span className="ga-field__required"> (required)</span> : null;
}

type FieldShellProps = Omit<FieldBaseProps, "id"> & { ids: FieldIds; children: ReactNode };

/** Label, control, hint and error in the standard layout. */
export function FieldShell({ ids, label, hint, error, required, hideLabel, children }: FieldShellProps) {
  return (
    <div className="ga-field">
      <label className={hideLabel ? "ga-field__label ga-visually-hidden" : "ga-field__label"} htmlFor={ids.inputId}>
        {label}
        <RequiredMark required={required} />
      </label>
      {children}
      <FieldMessages ids={ids} hint={hint} error={error} />
    </div>
  );
}

export function FieldMessages({
  ids,
  hint,
  error,
}: {
  ids: FieldIds;
  hint?: ReactNode;
  error?: ReactNode;
}) {
  return (
    <>
      {hint ? (
        <p className="ga-field__hint" id={ids.hintId}>
          {hint}
        </p>
      ) : null}
      {error ? (
        <p className="ga-field__error" id={ids.errorId}>
          {error}
        </p>
      ) : null}
    </>
  );
}
