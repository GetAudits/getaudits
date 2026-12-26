import { Children, Fragment, isValidElement, useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type KeyboardEvent, type ReactNode } from "react";
import { createPortal } from "react-dom";

/** The actions inside fragments and conditions, without the empty ones. */
export function flatActions(node: ReactNode): ReactNode[] {
  return Children.toArray(node).flatMap((child) =>
    isValidElement<{ children?: ReactNode }>(child) && child.type === Fragment ? flatActions(child.props.children) : [child],
  );
}

/**
 * The "..." menu at the end of a table row (023): a button that opens the row's own buttons and
 * links as a list. It is drawn over the page, so a table that scrolls sideways never cuts it off.
 * Arrows move; Escape, Tab, a click outside or scrolling the row away closes it, and focus returns to the button.
 */
export function RowMenu({ label, items }: { label: string; items: ReactNode[] }) {
  const [open, setOpen] = useState(false);
  const [place, setPlace] = useState<CSSProperties>({});
  const button = useRef<HTMLButtonElement>(null);
  const list = useRef<HTMLUListElement>(null);
  /** Where the button was when the menu opened. */
  const opened = useRef({ top: 0, left: 0 });
  const controls = () => [...(list.current?.querySelectorAll<HTMLElement>("a[href], button:not(:disabled)") ?? [])];

  function close(): void {
    setOpen(false);
    button.current?.focus();
  }

  useLayoutEffect(() => {
    if (!open || !button.current || !list.current) return;
    const at = button.current.getBoundingClientRect();
    opened.current = { top: at.top, left: at.left };
    const height = list.current.offsetHeight;
    const up = at.bottom + height + 8 > window.innerHeight && at.top > height;
    setPlace({ top: up ? at.top - height - 4 : at.bottom + 4, right: document.documentElement.clientWidth - at.right });
    controls()[0]?.focus({ preventScroll: true });
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const outside = (e: Event) => {
      const target = e.target as Node;
      if (target instanceof Element && target.classList.contains("ga-row-menu__scrim")) return;
      if (!list.current?.contains(target) && !button.current?.contains(target)) setOpen(false);
    };
    document.addEventListener("mousedown", outside);
    // Scrolling closes it from under the keyboard, so focus goes back to the button.
    const scrolled = (e: Event) => {
      if (list.current?.contains(e.target as Node)) return;
      // The event of a scroll from just before the click arrives after the menu opened.
      const at = button.current?.getBoundingClientRect();
      if (at && Math.abs(at.top - opened.current.top) < 1 && Math.abs(at.left - opened.current.left) < 1) return;
      const inside = list.current?.contains(document.activeElement);
      setOpen(false);
      if (inside) button.current?.focus({ preventScroll: true });
    };
    document.addEventListener("scroll", scrolled, true);
    return () => {
      document.removeEventListener("mousedown", outside);
      document.removeEventListener("scroll", scrolled, true);
    };
  }, [open]);

  function onKey(e: KeyboardEvent): void {
    const all = controls();
    const from = all.indexOf(document.activeElement as HTMLElement);
    const to: Record<string, number> = { ArrowDown: from + 1, ArrowUp: from - 1, Home: 0, End: all.length - 1 };
    if (e.key === "Escape" || e.key === "Tab") {
      if (e.key === "Escape") e.stopPropagation();
      close();
    } else if (e.key in to) {
      e.preventDefault();
      all[(to[e.key]! + all.length) % all.length]?.focus();
    }
  }

  return (
    <>
      <button
        ref={button}
        type="button"
        className="ga-row-menu"
        aria-label={label}
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        // Focus stays here when every action is disabled, so Escape has to work here too.
        onKeyDown={(e) => {
          if (open && e.key === "Escape") onKey(e);
        }}
      >
        <span aria-hidden="true">•••</span>
      </button>
      {open
        ? createPortal(
            <>
            {/* On a phone the menu is a sheet: a tap beside it closes it and presses nothing (029). */}
            <div className="ga-row-menu__scrim" aria-hidden="true" onClick={close} />
            <ul
              ref={list}
              className="ga-row-menu__list"
              aria-label={label}
              style={place}
              onKeyDown={onKey}
              onClick={(e) => {
                // After the item's own handler, so a dialog it opens returns focus to the button.
                if ((e.target as Element).closest("a, button")) close();
              }}
            >
              {items.map((item, i) => (
                <li key={i}>{item}</li>
              ))}
            </ul>
            </>,
            button.current?.closest("[data-theme]") ?? document.body,
          )
        : null}
    </>
  );
}
