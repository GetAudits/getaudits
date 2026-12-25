import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { NARROW_QUERY, useMediaQuery } from "../layout/useMediaQuery";
import { cx } from "../util";

export type SearchBoxProps = {
  /** Accessible name; shown visually only when `showLabel` is true. */
  label: string;
  /** Called after typing pauses, on Enter at once, and with "" on Escape. */
  onSearch: (text: string) => void;
  defaultValue?: string;
  /** Hint inside the box; when the label is hidden it defaults to the label (014 T4). */
  placeholder?: string;
  /** Pause in milliseconds before `onSearch` runs while typing. */
  debounceMs?: number;
  showLabel?: boolean;
};

export function SearchBox({
  label,
  onSearch,
  defaultValue = "",
  placeholder,
  debounceMs = 300,
  showLabel = false,
}: SearchBoxProps) {
  const id = useId();
  // A phone has no room for a list of what is searched; the label still says it to screen readers.
  const phone = useMediaQuery(NARROW_QUERY);
  const [text, setText] = useState(defaultValue);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const last = useRef(defaultValue);

  useEffect(
    () => () => {
      if (timer.current) clearTimeout(timer.current);
    },
    [],
  );

  function emit(value: string): void {
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
    const trimmed = value.trim();
    if (trimmed === last.current) return;
    last.current = trimmed;
    onSearch(trimmed);
  }

  function onChange(value: string): void {
    setText(value);
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => emit(value), debounceMs);
  }

  function onKeyDown(e: KeyboardEvent<HTMLInputElement>): void {
    if (e.key === "Enter") {
      e.preventDefault();
      emit(text);
    } else if (e.key === "Escape" && text !== "") {
      e.preventDefault();
      setText("");
      emit("");
    }
  }

  return (
    <div className="ga-search">
      <label htmlFor={id} className={cx(!showLabel && "ga-visually-hidden")}>
        {label}
      </label>
      <input
        id={id}
        type="search"
        className="ga-input ga-search__input"
        value={text}
        placeholder={phone && !showLabel ? "Search" : (placeholder ?? (showLabel ? undefined : label))}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={onKeyDown}
      />
    </div>
  );
}
