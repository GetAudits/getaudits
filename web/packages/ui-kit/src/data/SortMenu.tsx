import { useId } from "react";
import type { SortState } from "./DataTable";

export type SortMenuProps = {
  columns: { key: string; header: string }[];
  sort: SortState;
  onChange: (sort: SortState) => void;
  disabled?: boolean;
};

/** A list's order on a phone (029): what to sort by, and a button that turns the order round. */
export function SortMenu({ columns, sort, onChange, disabled = false }: SortMenuProps) {
  const id = useId();
  const up = sort?.direction === "asc";
  return (
    <div className="ga-sort" role="group" aria-label="Order">
      <label className="ga-visually-hidden" htmlFor={id}>
        Sort by
      </label>
      <select
        id={id}
        className="ga-input ga-select"
        value={sort?.key ?? ""}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value ? { key: e.target.value, direction: sort?.direction ?? "asc" } : null)}
      >
        {sort ? null : <option value="">Sort by</option>}
        {columns.map((c) => (
          <option key={c.key} value={c.key}>
            {c.header}
          </option>
        ))}
      </select>
      <button
        type="button"
        className="ga-sort__direction"
        aria-label={!sort ? "Choose what to sort by first" : up ? "Lowest first, change to highest first" : "Highest first, change to lowest first"}
        disabled={disabled || !sort}
        onClick={() => sort && onChange({ key: sort.key, direction: up ? "desc" : "asc" })}
      >
        <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
          <path d={up ? "M8 13V3M4 7l4-4 4 4" : "M8 3v10M4 9l4 4 4-4"} fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>
    </div>
  );
}
