import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { FieldMessages, RequiredMark, describedBy, useFieldIds, type FieldBaseProps } from "./Field";

export type TagFieldProps = FieldBaseProps & {
  value: string[];
  onChange: (tags: string[]) => void;
  placeholder?: string;
  maxTags?: number;
  disabled?: boolean;
  /** When given, only these tags can be added (offered as suggestions), in their listed spelling. */
  options?: string[];
  /** Shown under the box, given what was typed that is not listed: a button that adds it. */
  action?: (typed: string) => ReactNode;
};

/**
 * Tags. Free text, or with `options` a picker that accepts only listed tags. Enter or comma adds the typed tag, Backspace in an empty box removes the last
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
  options,
  action,
}: TagFieldProps) {
  const ids = useFieldIds(id);
  const [draft, setDraft] = useState("");
  const [miss, setMiss] = useState<string | null>(null);
  const listId = `${ids.inputId}-options`;
  const remaining = options?.filter((o) => !value.some((t) => t.toLowerCase() === o.toLowerCase()));
  const shownError = error ?? (miss ? (options?.length ? `"${miss}" is not in the list` : `"${miss}" is not in the list. There is nothing to choose yet`) : undefined);
  const typed = draft.trim();
  const unlisted = options && !options.some((o) => o.toLowerCase() === typed.toLowerCase()) ? typed : "";
  // A tag that arrives another way (added from here) finishes what was being typed.
  const count = useRef(value.length);
  useEffect(() => {
    if (value.length > count.current) {
      setDraft("");
      setMiss(null);
    }
    count.current = value.length;
  }, [value.length]);
  const full = maxTags !== undefined && value.length >= maxTags;

  function commit(): void {
    setMiss(null);
    if (!typed || full) return setDraft("");
    const tag = options ? options.find((o) => o.toLowerCase() === typed.toLowerCase()) : typed;
    if (tag === undefined) {
      // What was typed stays, to correct it or add it.
      setMiss(typed);
      return;
    }
    setDraft("");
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
      <div className="ga-tags" data-invalid={shownError ? "true" : undefined}>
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
          list={options ? listId : undefined}
          aria-invalid={shownError ? true : undefined}
          aria-describedby={describedBy(ids, hint, shownError)}
          onChange={(e) => {
            setDraft(e.target.value);
            setMiss(null);
          }}
          onKeyDown={onKeyDown}
          onBlur={commit}
        />
        {remaining ? (
          <datalist id={listId}>
            {remaining.map((o) => (
              <option key={o} value={o} />
            ))}
          </datalist>
        ) : null}
      </div>
      {/* Above the messages, so one appearing on blur does not move the button from under the pointer. */}
      {disabled || full ? null : action?.(unlisted)}
      <FieldMessages ids={ids} hint={hint} error={shownError} />
    </div>
  );
}
