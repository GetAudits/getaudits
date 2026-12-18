import { useState, type KeyboardEvent } from "react";
import { FieldMessages, RequiredMark, describedBy, useFieldIds, type FieldBaseProps } from "./Field";

export type TagFieldProps = FieldBaseProps & {
  value: string[];
  onChange: (tags: string[]) => void;
  placeholder?: string;
  maxTags?: number;
  disabled?: boolean;
};

/**
 * Free-text tags. Enter or comma adds the typed tag, Backspace in an empty box removes the last
 * one, and each tag has its own remove button. Duplicates (case ignored) are not added.
 */
export function TagField({
  label,
  hint,
  error,
  required,
  id,
  value,
  onChange,
  placeholder,
  maxTags,
  disabled,
}: TagFieldProps) {
  const ids = useFieldIds(id);
  const [draft, setDraft] = useState("");
  const full = maxTags !== undefined && value.length >= maxTags;

  function commit(): void {
    const tag = draft.trim();
    setDraft("");
    if (!tag || full) return;
    if (value.some((t) => t.toLowerCase() === tag.toLowerCase())) return;
    onChange([...value, tag]);
  }

  function onKeyDown(e: KeyboardEvent<HTMLInputElement>): void {
    if (e.key === "Enter" || e.key === ",") {
      e.preventDefault();
      commit();
    } else if (e.key === "Backspace" && draft === "" && value.length > 0) {
      onChange(value.slice(0, -1));
    }
  }

  return (
    <div className="ga-field">
      <label className="ga-field__label" htmlFor={ids.inputId}>
        {label}
        <RequiredMark required={required} />
      </label>
      <div className="ga-tags" data-invalid={error ? "true" : undefined}>
        {value.length > 0 ? (
          <ul className="ga-tags__list" aria-label={`${label}, selected`}>
            {value.map((tag) => (
              <li key={tag} className="ga-tag">
                <span>{tag}</span>
                <button
                  type="button"
                  className="ga-tag__remove"
                  aria-label={`Remove ${tag}`}
                  disabled={disabled}
                  onClick={() => onChange(value.filter((t) => t !== tag))}
                >
                  <span aria-hidden="true">×</span>
                </button>
              </li>
            ))}
          </ul>
        ) : null}
        <input
          id={ids.inputId}
          className="ga-tags__input"
          value={draft}
          placeholder={placeholder}
          disabled={disabled || full}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy(ids, hint, error)}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={onKeyDown}
          onBlur={commit}
        />
      </div>
      <FieldMessages ids={ids} hint={hint} error={error} />
    </div>
  );
}
