import type { KeyboardEvent } from "react";

export type TabItem<K extends string> = { key: K; label: string; count?: number };

export type TabsProps<K extends string> = {
  /** Accessible name of the tab list. */
  label: string;
  /** Prefix for element ids, unique on the page. */
  idPrefix: string;
  tabs: TabItem<K>[];
  value: K;
  onChange: (key: K) => void;
};

/** Tabs that switch one panel; arrow keys, Home and End move between them (same as the media remote's; remotes never import each other). */
export function Tabs<K extends string>({ label, idPrefix, tabs, value, onChange }: TabsProps<K>) {
  function move(e: KeyboardEvent) {
    const at = tabs.findIndex((t) => t.key === value);
    const next =
      e.key === "ArrowRight" ? (at + 1) % tabs.length
      : e.key === "ArrowLeft" ? (at - 1 + tabs.length) % tabs.length
      : e.key === "Home" ? 0
      : e.key === "End" ? tabs.length - 1
      : -1;
    if (next < 0) return;
    e.preventDefault();
    const key = tabs[next]!.key;
    // Choosing the tab already shown changes nothing (CodeAnt on #406: a pad must not reset).
    if (key !== value) onChange(key);
    document.getElementById(`${idPrefix}-tab-${key}`)?.focus();
  }
  return (
    <div className="ga-tabs" role="tablist" aria-label={label} onKeyDown={move}>
      {tabs.map((t) => (
        <button
          key={t.key}
          id={`${idPrefix}-tab-${t.key}`}
          type="button"
          role="tab"
          className="ga-tab"
          aria-selected={value === t.key}
          aria-controls={`${idPrefix}-panel`}
          tabIndex={value === t.key ? 0 : -1}
          onClick={() => {
            if (t.key !== value) onChange(t.key);
          }}
        >
          {t.count === undefined ? t.label : `${t.label} (${t.count})`}
        </button>
      ))}
    </div>
  );
}
