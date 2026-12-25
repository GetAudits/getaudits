import { useId, useState, type ReactNode } from "react";

export type PickOption = { id: string; label: string; hint?: string };

export type PickListProps = {
  legend: string;
  options: PickOption[];
  value: string[];
  onChange: (ids: string[]) => void;
  error?: string;
  disabled?: boolean;
  /** Shown when there is nothing to pick. */
  emptyText?: string;
  /** Label of a chosen id that is not offered (archived, out of scope, another checklist). */
  missingLabel?: string;
  /** An `AddHere` for a choice that is missing. */
  add?: ReactNode;
};

/** A searchable list of checkboxes for choosing several items; chosen ones stay listed first. */
export function PickList({ legend, options, value, onChange, error, disabled, emptyText = "Nothing to choose.", missingLabel = "No longer available", add }: PickListProps) {
  const id = useId();
  const [filter, setFilter] = useState("");
  const chosen = new Set(value);
  const text = filter.trim().toLowerCase();
  const shown = options
    .filter((o) => !text || chosen.has(o.id) || `${o.label} ${o.hint ?? ""}`.toLowerCase().includes(text))
    .sort((a, b) => Number(chosen.has(b.id)) - Number(chosen.has(a.id)));
  // Ids that are chosen but no longer offered (archived, out of scope) stay visible so they can be removed.
  const missing = value.filter((v) => !options.some((o) => o.id === v));
  function toggle(itemId: string, on: boolean) {
    onChange(on ? [...value, itemId] : value.filter((v) => v !== itemId));
  }
  return (
    <fieldset className="ga-picklist" aria-describedby={error ? `${id}-error` : undefined} disabled={disabled}>
      <legend>
        {legend} <span className="ga-picklist__count">({value.length} chosen)</span>
      </legend>
      {options.length > 8 ? (
        <input
          type="search"
          className="ga-input ga-picklist__filter"
          aria-label={`Filter ${legend.toLowerCase()}`}
          placeholder="Filter"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        />
      ) : null}
      {options.length === 0 && missing.length === 0 ? <p className="ga-picklist__empty">{emptyText}</p> : null}
      <ul className="ga-picklist__items">
        {missing.map((m) => (
          <li key={m}>
            <label>
              <input type="checkbox" checked onChange={() => toggle(m, false)} /> {missingLabel} ({m.slice(0, 8)})
            </label>
          </li>
        ))}
        {shown.map((o) => (
          <li key={o.id}>
            <label>
              <input type="checkbox" checked={chosen.has(o.id)} onChange={(e) => toggle(o.id, e.target.checked)} /> {o.label}
              {o.hint ? <span className="ga-picklist__hint"> {o.hint}</span> : null}
            </label>
          </li>
        ))}
      </ul>
      {add}
      {error ? (
        <p id={`${id}-error`} className="ga-field__error" role="alert">
          {error}
        </p>
      ) : null}
    </fieldset>
  );
}
