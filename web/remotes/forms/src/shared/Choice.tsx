import { useId, type KeyboardEvent, type ReactNode } from "react";

/** Tabs that switch what one panel shows (tabs pattern, arrow keys move and select). */
export function Tabs<T extends string>({
  label,
  value,
  options,
  onChange,
  children,
}: {
  label: string;
  value: T;
  options: { value: T; label: string }[];
  onChange: (value: T) => void;
  children: ReactNode;
}) {
  const base = useId();
  function onKey(e: KeyboardEvent<HTMLDivElement>): void {
    const at = options.findIndex((o) => o.value === value);
    const step = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (!step) return;
    e.preventDefault();
    const next = options[(at + step + options.length) % options.length]!;
    onChange(next.value);
    document.getElementById(`${base}-${next.value}`)?.focus();
  }
  return (
    <>
      <div role="tablist" aria-label={label} className="ga-forms-tabs" onKeyDown={onKey}>
        {options.map((o) => (
          <button
            key={o.value}
            id={`${base}-${o.value}`}
            type="button"
            role="tab"
            aria-selected={o.value === value}
            aria-controls={`${base}-panel`}
            tabIndex={o.value === value ? 0 : -1}
            className="ga-forms-tabs__tab"
            onClick={() => onChange(o.value)}
          >
            {o.label}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`${base}-panel`} aria-labelledby={`${base}-${value}`}>
        {children}
      </div>
    </>
  );
}

/** A small set of radio buttons shown as a segmented control. */
export function Segmented<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: T;
  options: { value: T; label: string }[];
  onChange: (value: T) => void;
}) {
  const name = useId();
  return (
    <fieldset className="ga-forms-segmented">
      <legend className="ga-visually-hidden">{label}</legend>
      {options.map((o) => (
        <label key={o.value} className="ga-forms-segmented__option">
          <input type="radio" name={name} value={o.value} checked={o.value === value} onChange={() => onChange(o.value)} />
          <span>{o.label}</span>
        </label>
      ))}
    </fieldset>
  );
}
