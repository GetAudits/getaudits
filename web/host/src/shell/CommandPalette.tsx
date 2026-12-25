import { Dialog, Icon, type MenuArea, type MenuPage } from "@getaudits/ui-kit";
import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { useNavigate } from "react-router";
import { pagesOf } from "../menu/areas";
import "./palette.css";

/** One line of the palette: a page and the area it is in. */
export type PaletteEntry = MenuPage & { area: string; icon: string };

export type CommandPaletteProps = {
  /** What the user may open: the same areas the menu shows, so entitlement is applied once. */
  areas: MenuArea[];
  onClose: () => void;
};

/** Pages whose name, or area name, contains every word typed, in menu order (023 FR-023-05). */
export function matchPages(areas: MenuArea[], text: string): PaletteEntry[] {
  const words = text.toLowerCase().split(/\s+/).filter(Boolean);
  return areas
    .flatMap((a) => pagesOf(a).map((p) => ({ ...p, area: a.label, icon: a.icon })))
    .filter((p) => words.every((w) => `${p.label} ${p.area}`.toLowerCase().includes(w)));
}

/**
 * The command palette (014, FR-014-07): Ctrl+K or Cmd+K opens it, typing narrows the list,
 * arrows move, Enter opens and Escape closes. The combobox pattern: focus stays in the box and
 * the active option is announced through `aria-activedescendant`. Loaded lazily by the shell.
 */
export default function CommandPalette({ areas, onClose }: CommandPaletteProps) {
  const navigate = useNavigate();
  const [text, setText] = useState("");
  const [active, setActive] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const listId = useId();
  const optionId = (i: number) => `${listId}-option-${i}`;
  const shown = useMemo(() => matchPages(areas, text), [areas, text]);
  const at = Math.min(active, Math.max(shown.length - 1, 0));

  // The list scrolls, so the chosen page is brought into view as the arrows move.
  const chosen = shown.length ? optionId(at) : undefined;
  useEffect(() => {
    if (chosen) document.getElementById(chosen)?.scrollIntoView?.({ block: "nearest" });
  }, [chosen]);

  const open = (item: PaletteEntry | undefined) => {
    if (!item) return;
    onClose();
    void navigate(item.href);
  };

  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (shown.length === 0) return;
      const step = e.key === "ArrowDown" ? 1 : -1;
      setActive((at + step + shown.length) % shown.length);
    } else if (e.key === "Home" && shown.length) {
      e.preventDefault();
      setActive(0);
    } else if (e.key === "End" && shown.length) {
      e.preventDefault();
      setActive(shown.length - 1);
    } else if (e.key === "Enter") {
      e.preventDefault();
      open(shown[at]);
    }
  };

  return (
    <Dialog open title="Go to" onClose={onClose} initialFocusRef={input} closeOnOverlayClick size="sm">
      <div className="ga-palette">
        <input
          ref={input}
          className="ga-input ga-palette__input"
          type="text"
          role="combobox"
          aria-label="Find a page"
          aria-expanded="true"
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={chosen}
          placeholder="Type a page name"
          autoComplete="off"
          spellCheck={false}
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            setActive(0);
          }}
          onKeyDown={onKeyDown}
        />
        <ul id={listId} className="ga-palette__list" role="listbox" aria-label="Pages">
          {shown.map((item, i) => (
            <li
              key={item.id}
              id={optionId(i)}
              role="option"
              aria-selected={i === at}
              className="ga-palette__option"
              onMouseMove={() => setActive(i)}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => open(item)}
            >
              <Icon name={item.icon} size={18} />
              <span className="ga-palette__label">{item.label}</span>
              <span className="ga-palette__group">{item.area}</span>
            </li>
          ))}
        </ul>
        {shown.length === 0 ? (
          <p className="ga-palette__empty" role="status">
            No page matches "{text}".
          </p>
        ) : null}
        <p className="ga-palette__keys" aria-hidden="true">
          <kbd>↑</kbd> <kbd>↓</kbd> to move, <kbd>Enter</kbd> to open, <kbd>Esc</kbd> to close
        </p>
      </div>
    </Dialog>
  );
}
