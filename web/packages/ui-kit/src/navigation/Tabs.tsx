import { type KeyboardEvent, useState } from "react";

export type TabItem<K extends string> = { key: K; label: string; count?: number };

export type TabsProps<K extends string> = {
  /** Accessible name of the tab list. */
  label: string;
  /** Prefix for element ids, unique on the page; the panel's id is `<idPrefix>-panel`. */
  idPrefix: string;
  tabs: TabItem<K>[];
  value: K;
  /** Called only when a different tab is chosen. */
  onChange: (key: K) => void;
  /** `line` (default): an underline under the chosen tab. `segmented`: two to four views of one set. */
  variant?: "line" | "segmented";
  /** `auto` (default): arrows select. `manual`: arrows move focus, Enter, Space or a click select. */
  activation?: "auto" | "manual";
};

const tabId = (prefix: string, key: string) => `${prefix}-tab-${key}`;

/**
 * Tabs (014 FR-014-05), the WAI-ARIA tabs pattern: Right and Left move with wrap, Home and End
 * go to the ends, only one tab is in the tab order. The caller renders the panel with
 * `tabPanelProps`. Shared by every remote; no remote keeps its own copy.
 */
export function Tabs<K extends string>({
  label,
  idPrefix,
  tabs,
  value,
  onChange,
  variant = "line",
  activation = "auto",
}: TabsProps<K>) {
  // With manual activation focus can rest on a tab that is not selected.
  const [focusKey, setFocusKey] = useState<K | null>(null);
  const tabStop = activation === "manual" && focusKey ? focusKey : value;

  function choose(key: K) {
    if (key !== value) onChange(key);
  }

  function move(e: KeyboardEvent) {
    const from = tabs.findIndex((t) => t.key === tabStop);
    const next =
      e.key === "ArrowRight" ? (from + 1) % tabs.length
      : e.key === "ArrowLeft" ? (from - 1 + tabs.length) % tabs.length
      : e.key === "Home" ? 0
      : e.key === "End" ? tabs.length - 1
      : -1;
    if (next < 0) return;
    e.preventDefault();
    const key = tabs[next]!.key;
    if (activation === "manual") setFocusKey(key);
    else choose(key);
    document.getElementById(tabId(idPrefix, key))?.focus();
  }

  return (
    <div
      className={variant === "segmented" ? "ga-tabs ga-tabs--segmented" : "ga-tabs"}
      role="tablist"
      aria-label={label}
      onKeyDown={move}
      onBlur={(e) => {
        // Leaving the list puts the tab stop back on the chosen tab.
        if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setFocusKey(null);
      }}
    >
      {tabs.map((t) => (
        <button
          key={t.key}
          id={tabId(idPrefix, t.key)}
          type="button"
          role="tab"
          className="ga-tab"
          aria-selected={value === t.key}
          aria-controls={`${idPrefix}-panel`}
          tabIndex={tabStop === t.key ? 0 : -1}
          onClick={() => {
            setFocusKey(null);
            choose(t.key);
          }}
        >
          {t.label}
          {t.count === undefined ? null : (
            <>
              {" "}
              <span className="ga-tab__count">
                <span className="ga-visually-hidden">(</span>
                {t.count}
                <span className="ga-visually-hidden">)</span>
              </span>
            </>
          )}
        </button>
      ))}
    </div>
  );
}

/** Props for the panel the tabs control. */
export function tabPanelProps(idPrefix: string, value: string) {
  return {
    id: `${idPrefix}-panel`,
    role: "tabpanel" as const,
    "aria-labelledby": tabId(idPrefix, value),
    tabIndex: 0,
  };
}
