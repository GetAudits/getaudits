import { useId, useState, type ReactNode } from "react";

export type PickOption = { id: string; label: string };

export type PickGroupProps = {
  legend: string;
  options: PickOption[];
  selected: string[];
  onChange: (ids: string[]) => void;
  /** Shown when there is nothing to pick. */
  empty: string;
  error?: string;
  /** Shown under the list, for example a button that adds a missing choice (024). */
  action?: ReactNode;
  /** Offers a filter box once the list is longer than this. */
  filterFrom?: number;
};

/** A named group of checkboxes with an optional filter, for the wizard's picks (FR-004-03). */
export function PickGroup({ legend, options, selected, onChange, empty, error, action, filterFrom = 8 }: PickGroupProps) {
  const [filter, setFilter] = useState("");
  const errorId = useId();
  const filterId = useId();
  const needle = filter.trim().toLowerCase();
  const shown = needle ? options.filter((o) => o.label.toLowerCase().includes(needle)) : options;
  const toggle = (id: string, on: boolean) => onChange(on ? [...selected, id] : selected.filter((s) => s !== id));
  return (
    <fieldset className="ga-schedules-picks" aria-describedby={error ? errorId : undefined}>
      <legend className="ga-field__label">{legend}</legend>
      {options.length > filterFrom ? (
        <div className="ga-schedules-picks__filter">
          <label htmlFor={filterId}>Filter {legend.toLowerCase()}</label>
          <input id={filterId} type="search" value={filter} onChange={(e) => setFilter(e.target.value)} />
        </div>
      ) : null}
      {options.length === 0 ? <p className="ga-field__hint">{empty}</p> : null}
      <ul className="ga-schedules-picks__list">
        {shown.map((o) => (
          <li key={o.id}>
            <label>
              <input
                type="checkbox"
                checked={selected.includes(o.id)}
                onChange={(e) => toggle(o.id, e.target.checked)}
              />{" "}
              {o.label}
            </label>
          </li>
        ))}
      </ul>
      {action}
      {error ? (
        <p className="ga-field__error" id={errorId}>
          {error}
        </p>
      ) : null}
    </fieldset>
  );
}

/** "1 location: London site" or "3 locations: A, B, C", for what the picks resolve to. */
export function resolvedText(n: number, one: string, many: string, names: string[]): string {
  if (n === 0) return `No ${many} yet`;
  const shown = names.slice(0, 5).join(", ");
  const more = names.length > 5 ? ` and ${names.length - 5} more` : "";
  return `${n} ${n === 1 ? one : many}: ${shown}${more}`;
}
