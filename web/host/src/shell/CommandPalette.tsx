import { Dialog, Icon, type SidebarGroup, type SidebarItem } from "@getaudits/ui-kit";
import { useId, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { useNavigate } from "react-router";
import "./palette.css";

export type CommandPaletteProps = {
  /** What the user may open: the same list the menu shows, so entitlement is applied once. */
  items: SidebarItem[];
  groups: SidebarGroup[];
  onClose: () => void;
};

/** Items whose name, or group name, contains every word typed, in menu order. */
export function matchItems(items: SidebarItem[], groups: SidebarGroup[], text: string): SidebarItem[] {
  const words = text.toLowerCase().split(/\s+/).filter(Boolean);
  if (words.length === 0) return items;
  const groupName = new Map(groups.map((g) => [g.id, g.label.toLowerCase()]));
  return items.filter((item) => {
    const haystack = `${item.label.toLowerCase()} ${groupName.get(item.group ?? "") ?? ""}`;
    return words.every((w) => haystack.includes(w));
  });
}

/**
 * The command palette (014, FR-014-07): Ctrl+K or Cmd+K opens it, typing narrows the list,
 * arrows move, Enter opens and Escape closes. The combobox pattern: focus stays in the box and
 * the active option is announced through `aria-activedescendant`. Loaded lazily by the shell.
 */
export default function CommandPalette({ items, groups, onClose }: CommandPaletteProps) {
  const navigate = useNavigate();
  const [text, setText] = useState("");
  const [active, setActive] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const listId = useId();
  const optionId = (i: number) => `${listId}-option-${i}`;
  const shown = useMemo(() => matchItems(items, groups, text), [items, groups, text]);
  const at = Math.min(active, Math.max(shown.length - 1, 0));
  const groupLabel = new Map(groups.map((g) => [g.id, g.label]));

  const open = (item: SidebarItem | undefined) => {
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
          aria-label="Find a module"
          aria-expanded="true"
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={shown.length ? optionId(at) : undefined}
          placeholder="Type a module name"
          autoComplete="off"
          spellCheck={false}
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            setActive(0);
          }}
          onKeyDown={onKeyDown}
        />
        <ul id={listId} className="ga-palette__list" role="listbox" aria-label="Modules">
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
              {item.icon ? <Icon name={item.icon} size={18} /> : <span className="ga-palette__dot" aria-hidden="true" />}
              <span className="ga-palette__label">{item.label}</span>
              {item.group && groupLabel.has(item.group) ? (
                <span className="ga-palette__group">{groupLabel.get(item.group)}</span>
              ) : null}
            </li>
          ))}
        </ul>
        {shown.length === 0 ? (
          <p className="ga-palette__empty" role="status">
            No module matches "{text}".
          </p>
        ) : null}
        <p className="ga-palette__keys" aria-hidden="true">
          <kbd>↑</kbd> <kbd>↓</kbd> to move, <kbd>Enter</kbd> to open, <kbd>Esc</kbd> to close
        </p>
      </div>
    </Dialog>
  );
}
