import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";

export type MenuItem = { label: string; onSelect: () => void; tone?: "danger" };

/**
 * A button that opens a list of actions (menu button pattern). Arrow keys move between items,
 * Home and End jump, Escape closes and returns focus to the button.
 */
export function RowMenu({ label, items }: { label: string; items: MenuItem[] }) {
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const id = useId();

  useEffect(() => {
    if (!open) return;
    list.current?.querySelector<HTMLButtonElement>("button")?.focus();
    function outside(e: MouseEvent) {
      if (!list.current?.contains(e.target as Node) && e.target !== button.current) setOpen(false);
    }
    document.addEventListener("mousedown", outside);
    return () => document.removeEventListener("mousedown", outside);
  }, [open]);

  function close(): void {
    setOpen(false);
    button.current?.focus();
  }

  function onKey(e: KeyboardEvent<HTMLUListElement>): void {
    const buttons = [...(list.current?.querySelectorAll<HTMLButtonElement>("button") ?? [])];
    const at = buttons.indexOf(document.activeElement as HTMLButtonElement);
    const move: Record<string, number> = { ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: buttons.length - 1 };
    if (e.key === "Escape" || e.key === "Tab") {
      if (e.key === "Escape") e.preventDefault();
      close();
    } else if (e.key in move) {
      e.preventDefault();
      buttons[(move[e.key]! + buttons.length) % buttons.length]?.focus();
    }
  }

  return (
    <div className="ga-forms-menu">
      <button
        ref={button}
        type="button"
        className="ga-button ga-button--sm ga-button--ghost"
        aria-label={label}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? id : undefined}
        onClick={() => setOpen((o) => !o)}
      >
        Actions
      </button>
      {open ? (
        <ul ref={list} id={id} role="menu" aria-label={label} className="ga-forms-menu__list" onKeyDown={onKey}>
          {items.map((item) => (
            <li key={item.label} role="none">
              <button
                type="button"
                role="menuitem"
                tabIndex={-1}
                className={item.tone === "danger" ? "ga-forms-menu__item ga-forms-menu__item--danger" : "ga-forms-menu__item"}
                onClick={() => {
                  setOpen(false);
                  item.onSelect();
                }}
              >
                {item.label}
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
