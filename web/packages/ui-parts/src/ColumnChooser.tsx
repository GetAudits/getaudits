import { useEffect, useId, useRef, useState } from "react";
import "./chooser.css";

export type ChooserColumn = { key: string; label: string; locked?: boolean };

export type ColumnChooserProps = {
  columns: ChooserColumn[];
  visible: string[];
  onChange: (visible: string[]) => void;
  label?: string;
};

/** Show or hide table columns (FR-002-05). Locked columns always stay. */
export function ColumnChooser({ columns, visible, onChange, label = "Columns" }: ColumnChooserProps) {
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const buttonRef = useRef<HTMLButtonElement>(null);
  const wrapRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    function onDocClick(event: MouseEvent) {
      if (!wrapRef.current?.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, [open]);

  function toggle(key: string) {
    const shown = new Set(visible);
    if (shown.has(key)) shown.delete(key);
    else shown.add(key);
    onChange(columns.filter((c) => c.locked || shown.has(c.key)).map((c) => c.key));
  }

  return (
    <div
      className="ga-chooser"
      ref={wrapRef}
      onKeyDown={(event) => {
        if (event.key === "Escape" && open) {
          event.stopPropagation();
          setOpen(false);
          buttonRef.current?.focus();
        }
      }}
    >
      <button
        ref={buttonRef}
        type="button"
        className="ga-button ga-button--secondary"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((v) => !v)}
      >
        {label}
      </button>
      <fieldset id={panelId} className="ga-chooser__panel" hidden={!open}>
        <legend className="ga-visually-hidden">{label}</legend>
        {columns.map((column) => {
          const id = `${panelId}-${column.key}`;
          return (
            <div key={column.key} className="ga-check">
              <input
                id={id}
                type="checkbox"
                className="ga-check__input"
                checked={column.locked || visible.includes(column.key)}
                disabled={column.locked}
                onChange={() => toggle(column.key)}
              />
              <label className="ga-check__label" htmlFor={id}>
                {column.label}
              </label>
            </div>
          );
        })}
      </fieldset>
    </div>
  );
}
