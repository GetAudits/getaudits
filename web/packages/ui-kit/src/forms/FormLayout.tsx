import type { MouseEvent, ReactNode } from "react";

export type FormRowProps = { children: ReactNode; columns?: 1 | 2 | 3 };

/** Places fields side by side on wide screens and stacks them on narrow ones. */
export function FormRow({ children, columns = 2 }: FormRowProps) {
  return <div className={`ga-form-row ga-form-row--${columns}`}>{children}</div>;
}

export type FormError = { message: string; /** id of the control to move focus to */ field?: string };

export type FormErrorsProps = { errors: FormError[]; title?: string };

/** Error summary shown at the top of a form after a failed submit. */
export function FormErrors({ errors, title = "Please fix the following" }: FormErrorsProps) {
  if (errors.length === 0) return null;
  function focusField(e: MouseEvent<HTMLAnchorElement>, field: string): void {
    const target = document.getElementById(field);
    if (!target) return;
    e.preventDefault();
    target.focus();
  }
  return (
    <div className="ga-form-errors" role="alert">
      <p className="ga-form-errors__title">{title}</p>
      <ul>
        {errors.map((err, i) => (
          <li key={`${err.field ?? ""}-${i}`}>
            {err.field ? (
              <a href={`#${err.field}`} onClick={(e) => focusField(e, err.field!)}>
                {err.message}
              </a>
            ) : (
              err.message
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
