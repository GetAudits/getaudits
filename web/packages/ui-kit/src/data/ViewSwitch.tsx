import { useState } from "react";
import { Icon } from "../states/Icon";

export type ListView = "list" | "grid";

const KEY = "ga.views";

function saved(): Record<string, ListView> {
  try {
    return (JSON.parse(localStorage.getItem(KEY) ?? "{}") as Record<string, ListView> | null) ?? {};
  } catch {
    return {};
  }
}

/** List or grid for one named list, remembered in this browser (023). */
export function useListView(name: string, first: ListView = "list"): [ListView, (view: ListView) => void] {
  const [view, setView] = useState<ListView>(() => {
    const was = saved()[name];
    return was === "list" || was === "grid" ? was : first;
  });
  return [
    view,
    (next) => {
      setView(next);
      try {
        localStorage.setItem(KEY, JSON.stringify({ ...saved(), [name]: next }));
      } catch {
        // Storage is off: the choice lasts until the page closes.
      }
    },
  ];
}

/** Two icon buttons that show the same records as rows or as cards. */
export function ViewSwitch({ view, onChange }: { view: ListView; onChange: (view: ListView) => void }) {
  return (
    <div className="ga-switch ga-switch--icons" role="group" aria-label="Layout">
      {(["list", "grid"] as const).map((v) => {
        const label = v === "list" ? "List" : "Grid";
        return (
          <button key={v} type="button" aria-label={label} title={label} aria-pressed={v === view} onClick={() => onChange(v)}>
            <Icon name={v} size={18} />
          </button>
        );
      })}
    </div>
  );
}
