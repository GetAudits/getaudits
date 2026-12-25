import {
  useEffect,
  useRef,
  useState,
  type KeyboardEvent,
  type PointerEvent,
  type ReactNode,
} from "react";
import { cx } from "./util";
import "./reorder.css";

/** A copy of `list` with the item at `from` moved to `to`; the same list when the move is a no-op. */
export function moveItem<T>(list: readonly T[], from: number, to: number): T[] {
  const n = list.length;
  if (from === to || from < 0 || to < 0 || from >= n || to >= n) return list as T[];
  const next = list.slice();
  const [item] = next.splice(from, 1);
  next.splice(to, 0, item as T);
  return next;
}

/** Moves an item one place; a move that is not possible is left out. */
export type ItemMoves = { up?: () => void; down?: () => void };

export type ReorderListProps<T> = {
  /** Accessible name of the list. */
  label: string;
  items: readonly T[];
  getKey: (item: T) => string;
  /** Plain-text name used in button labels and announcements. */
  getLabel: (item: T) => string;
  /** Called with the old and new index; the caller reorders its own state. */
  onMove: (from: number, to: number) => void;
  /** `moves` holds the moves open to this item, for a menu of its own (029). */
  renderItem: (item: T, index: number, moves: ItemMoves) => ReactNode;
  /**
   * No arrow buttons, and a handle that shows on hover and focus (029). The caller offers `moves`
   * in the item's menu, inside an element marked `data-reorder-menu`, which gets the focus back.
   */
  quiet?: boolean;
  /** Read only: no handle or move buttons. */
  disabled?: boolean;
  className?: string;
};

type Drag = { from: number; to: number; pointerId: number };
type Focus = { key: string; control: "up" | "down" | "handle" | "menu" };

/**
 * A list the user can reorder with a pointer drag on the handle, the arrow, Home and End keys on
 * the handle, or the Move up and Move down buttons. Every move is announced in a live region and
 * focus stays with the moved item, so a keyboard user can keep moving it.
 */
export function ReorderList<T>({
  label,
  items,
  getKey,
  getLabel,
  onMove,
  renderItem,
  disabled = false,
  quiet = false,
  className,
}: ReorderListProps<T>) {
  const listRef = useRef<HTMLUListElement>(null);
  const [drag, setDrag] = useState<Drag | null>(null);
  const [message, setMessage] = useState("");
  const pendingFocus = useRef<Focus | null>(null);

  useEffect(() => {
    const want = pendingFocus.current;
    if (!want || !listRef.current) return;
    pendingFocus.current = null;
    const row = listRef.current.querySelector<HTMLElement>(`[data-key="${CSS.escape(want.key)}"]`);
    if (!row) return;
    if (want.control === "menu") {
      row.querySelector<HTMLButtonElement>("[data-reorder-menu] button")?.focus();
      return;
    }
    const pick = (control: string) =>
      row.querySelector<HTMLButtonElement>(`[data-control="${control}"]:not([disabled])`);
    const fallback = want.control === "down" ? "up" : want.control === "up" ? "down" : "handle";
    (pick(want.control) ?? pick(fallback) ?? pick("handle"))?.focus();
  });

  const move = (from: number, to: number, control: Focus["control"]) => {
    const item = items[from];
    if (item === undefined || to < 0 || to >= items.length || to === from) return;
    pendingFocus.current = { key: getKey(item), control };
    setMessage(`${getLabel(item)} moved to position ${to + 1} of ${items.length}.`);
    onMove(from, to);
  };

  const slotAt = (clientY: number, from: number): number => {
    const rows = Array.from(listRef.current?.children ?? []) as HTMLElement[];
    for (let i = 0; i < rows.length; i += 1) {
      const box = rows[i]!.getBoundingClientRect();
      if (clientY < box.top + box.height / 2) return i > from ? i - 1 : i;
    }
    return rows.length - 1;
  };

  const onHandleKey = (event: KeyboardEvent<HTMLButtonElement>, index: number) => {
    if (drag && event.key === "Escape") {
      event.preventDefault();
      const item = items[drag.from];
      setDrag(null);
      if (item !== undefined) setMessage(`Move of ${getLabel(item)} cancelled.`);
      return;
    }
    const target =
      event.key === "ArrowUp"
        ? index - 1
        : event.key === "ArrowDown"
          ? index + 1
          : event.key === "Home"
            ? 0
            : event.key === "End"
              ? items.length - 1
              : null;
    if (target === null) return;
    event.preventDefault();
    move(index, target, "handle");
  };

  const onPointerDown = (event: PointerEvent<HTMLButtonElement>, index: number) => {
    if (event.button !== 0) return;
    event.currentTarget.setPointerCapture?.(event.pointerId);
    setDrag({ from: index, to: index, pointerId: event.pointerId });
  };

  const onPointerMove = (event: PointerEvent<HTMLButtonElement>) => {
    if (!drag || event.pointerId !== drag.pointerId) return;
    const to = slotAt(event.clientY, drag.from);
    if (to !== drag.to) setDrag({ ...drag, to });
  };

  const onPointerUp = (event: PointerEvent<HTMLButtonElement>) => {
    if (!drag || event.pointerId !== drag.pointerId) return;
    const to = slotAt(event.clientY, drag.from);
    setDrag(null);
    move(drag.from, to, "handle");
  };

  const dropMark = (index: number): "before" | "after" | undefined => {
    if (!drag || drag.to === drag.from || index !== drag.to) return undefined;
    return drag.to > drag.from ? "after" : "before";
  };

  return (
    <div className={cx("ga-reorder", quiet && "ga-reorder--quiet", className)}>
      <ul ref={listRef} className="ga-reorder__list" aria-label={label}>
        {items.map((item, index) => {
          const key = getKey(item);
          const name = getLabel(item);
          return (
            <li
              key={key}
              data-key={key}
              data-drop={dropMark(index)}
              className={cx("ga-reorder__item", drag?.from === index && "ga-reorder__item--dragging")}
            >
              {!disabled && (
                <button
                  type="button"
                  className="ga-reorder__handle"
                  data-control="handle"
                  aria-label={`Drag ${name}`}
                  title="Drag, or use the arrow keys, to move"
                  onKeyDown={(e) => onHandleKey(e, index)}
                  onPointerDown={(e) => onPointerDown(e, index)}
                  onPointerMove={onPointerMove}
                  onPointerUp={onPointerUp}
                  onPointerCancel={() => setDrag(null)}
                >
                  <span aria-hidden="true">⋮⋮</span>
                </button>
              )}
              <div className="ga-reorder__body">{renderItem(item, index, {
                up: !disabled && index > 0 ? () => move(index, index - 1, "menu") : undefined,
                down: !disabled && index < items.length - 1 ? () => move(index, index + 1, "menu") : undefined,
              })}</div>
              {!disabled && !quiet && (
                <span className="ga-reorder__moves">
                  <button
                    type="button"
                    className="ga-reorder__move"
                    data-control="up"
                    aria-label={`Move ${name} up`}
                    disabled={index === 0}
                    onClick={() => move(index, index - 1, "up")}
                  >
                    <span aria-hidden="true">↑</span>
                  </button>
                  <button
                    type="button"
                    className="ga-reorder__move"
                    data-control="down"
                    aria-label={`Move ${name} down`}
                    disabled={index === items.length - 1}
                    onClick={() => move(index, index + 1, "down")}
                  >
                    <span aria-hidden="true">↓</span>
                  </button>
                </span>
              )}
            </li>
          );
        })}
      </ul>
      <p role="status" aria-live="polite" className="ga-visually-hidden">
        {message}
      </p>
    </div>
  );
}
