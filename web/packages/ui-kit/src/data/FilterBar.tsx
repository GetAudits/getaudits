import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { Button } from "../forms/Button";
import { SelectField, type SelectFieldProps } from "../forms/inputs";
import { SidePanel } from "../layout/SidePanel";
import { NARROW_QUERY, useMediaQuery } from "../layout/useMediaQuery";
import { Dialog } from "../overlays/Dialog";

/** One applied filter, shown as a removable chip. */
export type FilterChip = {
  key: string;
  /** What the chip says, for example "Status: Open". */
  label: string;
  onRemove: () => void;
};

export type FilterBarProps = {
  children?: ReactNode;
  label?: string;
  /** Number of filters set; shows "Clear filters" when above 0 and `onClear` is given (used when there are no chips). */
  activeCount?: number;
  onClear?: () => void;
  /** The search box, placed first in the toolbar (014). */
  search?: ReactNode;
  /** Applied filters; when given they show as chips with "Clear all" (014). */
  chips?: FilterChip[];
  /** Number of results the filters give; announced politely when it changes. */
  resultCount?: number;
  /** Words for the count, for example (n) => `${n} audits`. Default "n results". */
  resultLabel?: (count: number) => string;
  /** Rarely used filters, shown in a "More filters" side panel. */
  more?: ReactNode;
  /** Number of the filters in `more` that are set, shown on its button. */
  moreCount?: number;
  /** Called by Apply in the More filters panel and the phone sheet (018); without it they show Done. */
  onApply?: () => void;
  /** Clears only the filters in `more`; shows Clear in the More filters panel (018). */
  onClearMore?: () => void;
};

const defaultResultLabel = (n: number) => `${n} ${n === 1 ? "result" : "results"}`;

/**
 * The filter toolbar of a list screen, in a labelled search landmark: search first, then
 * compact filter buttons, a "More filters" panel, the result count, and the applied filters
 * as chips with "Clear all". Callers that pass only children render as before.
 */
export function FilterBar({
  children,
  label = "Filters",
  activeCount = 0,
  onClear,
  search,
  chips,
  resultCount,
  resultLabel = defaultResultLabel,
  more,
  moreCount = 0,
  onApply,
  onClearMore,
}: FilterBarProps) {
  const [moreOpen, setMoreOpen] = useState(false);
  const [sheetOpen, setSheetOpen] = useState(false);
  const moreId = useId();
  const moreButton = useRef<HTMLButtonElement>(null);
  // Below 48rem every filter moves into one full-height sheet (018, FR-018-04).
  const phone = useMediaQuery(NARROW_QUERY) && Boolean(children || more);
  const setCount = chips ? chips.length : activeCount;
  const closeMore = () => {
    setMoreOpen(false);
    moreButton.current?.focus();
  };
  const applyMore = () => {
    onApply?.();
    closeMore();
  };
  const count =
    resultCount === undefined ? null : (
      <p className="ga-filter-bar__count" role="status">
        {resultLabel(resultCount)}
      </p>
    );
  const chipRow = chips && chips.length > 0 ? <FilterChips chips={chips} onClear={onClear} /> : null;

  if (phone) {
    const apply = () => {
      onApply?.();
      setSheetOpen(false);
    };
    return (
      <div className="ga-filter-bar ga-filter-bar--phone" role="search" aria-label={label}>
        <div className="ga-filter-bar__row">
          {search ? <div className="ga-filter-bar__search">{search}</div> : null}
          <Button variant="secondary" size="sm" aria-haspopup="dialog" onClick={() => setSheetOpen(true)}>
            {setCount > 0 ? `Filters (${setCount})` : "Filters"}
          </Button>
          {count}
        </div>
        {chipRow}
        <Dialog
          open={sheetOpen}
          title="Filters"
          onClose={() => setSheetOpen(false)}
          footer={
            <>
              {onClear ? (
                <Button variant="ghost" onClick={onClear}>
                  Clear all
                </Button>
              ) : null}
              <Button onClick={apply}>{onApply ? "Apply" : "Done"}</Button>
            </>
          }
        >
          <div className="ga-filter-bar__sheet">
            {children}
            {more}
          </div>
        </Dialog>
      </div>
    );
  }

  return (
    <div className="ga-filter-bar" role="search" aria-label={label}>
      <div className="ga-filter-bar__row">
        {search ? <div className="ga-filter-bar__search">{search}</div> : null}
        <div className="ga-filter-bar__controls">{children}</div>
        {more ? (
          <Button
            ref={moreButton}
            variant="ghost"
            size="sm"
            aria-expanded={moreOpen}
            aria-controls={moreId}
            onClick={() => (moreOpen ? closeMore() : setMoreOpen(true))}
          >
            {moreCount > 0 ? `More filters (${moreCount})` : "More filters"}
          </Button>
        ) : null}
        {count}
        {!chips && onClear && activeCount > 0 ? (
          <Button variant="ghost" size="sm" onClick={onClear}>
            Clear filters ({activeCount})
          </Button>
        ) : null}
      </div>
      {chipRow}
      {more ? (
        // Kept mounted while closed so a half-typed field keeps its text.
        <div id={moreId} hidden={!moreOpen}>
          <SidePanel
            title="More filters"
            onClose={closeMore}
            footer={
              <>
                {onClearMore ? (
                  <Button variant="ghost" onClick={onClearMore}>
                    Clear
                  </Button>
                ) : null}
                <Button onClick={applyMore}>{onApply ? "Apply" : "Done"}</Button>
              </>
            }
          >
            <div className="ga-filter-bar__more">{more}</div>
          </SidePanel>
        </div>
      ) : null}
    </div>
  );
}

export type FilterChipsProps = {
  chips: FilterChip[];
  /** Shows "Clear all" when given. */
  onClear?: () => void;
  label?: string;
};

/** Applied filters as removable chips, with "Clear all". */
export function FilterChips({ chips, onClear, label = "Applied filters" }: FilterChipsProps) {
  if (chips.length === 0) return null;
  return (
    <div className="ga-filter-chips">
      <ul className="ga-filter-chips__list" aria-label={label}>
        {chips.map((chip) => (
          <li key={chip.key} className="ga-filter-chip">
            <span className="ga-filter-chip__label">{chip.label}</span>
            <button
              type="button"
              className="ga-filter-chip__remove"
              aria-label={`Remove filter ${chip.label}`}
              onClick={chip.onRemove}
            >
              <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true" focusable="false">
                <path d="M3 3l6 6M9 3l-6 6" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
              </svg>
            </button>
          </li>
        ))}
      </ul>
      {onClear ? (
        <Button variant="ghost" size="sm" onClick={onClear}>
          Clear all
        </Button>
      ) : null}
    </div>
  );
}

export type FilterButtonProps = {
  /** True when the summary only says that nothing is chosen, such as "All": not drawn as in use. */
  idle?: boolean;
  /** The filter's name, for example "Status". */
  label: string;
  /** The value set, for example "Open"; shown on the button when given. */
  summary?: string;
  /** The field or fields that set the filter. */
  children: ReactNode;
  /** Which edge the popover lines up with; "end" for a button at the right of a bar. */
  align?: "start" | "end";
  /** Shown on the button instead of the label and caret, such as an initials mark (016 T1). */
  content?: ReactNode;
  /** The button's accessible name when `content` is not words, for example "Account, Sam Lee". */
  buttonLabel?: string;
  /** Whether the popover ends with a "Done" button; a menu of links leaves it out. */
  done?: boolean;
  /** Called each time the popover closes, however it closes; a toolbar applies its filter here (018). */
  onClose?: () => void;
};

/**
 * A compact filter button that shows a small popover holding the filter's field (the disclosure
 * pattern: the button says whether it is open and which region it controls).
 * Escape, "Done" or a click outside closes it and focus returns to the button.
 */
export function FilterButton({ label, summary, children, align = "start", content, buttonLabel, done = true, idle = false, onClose }: FilterButtonProps) {
  const [open, setOpen] = useState(false);
  const wasOpen = useRef(false);
  const closed = useRef(onClose);
  closed.current = onClose;
  useEffect(() => {
    if (wasOpen.current && !open) closed.current?.();
    wasOpen.current = open;
  }, [open]);
  const popId = useId();
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const pop = useRef<HTMLDivElement>(null);

  const close = (refocus: boolean) => {
    setOpen(false);
    if (refocus) button.current?.focus();
  };

  useEffect(() => {
    if (!open) return;
    pop.current?.querySelector<HTMLElement>("input, select, textarea, button")?.focus();
    const onDown = (e: MouseEvent) => {
      if (root.current && !root.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, [open]);

  return (
    <div
      ref={root}
      className="ga-filter-button"
      onKeyDown={(e) => {
        if (e.key === "Escape" && open) {
          e.stopPropagation();
          close(true);
        }
      }}
    >
      <button
        ref={button}
        type="button"
        className={content ? "ga-filter-button__trigger ga-filter-button__trigger--plain" : "ga-filter-button__trigger"}
        data-active={summary && !idle ? "true" : undefined}
        aria-expanded={open}
        aria-controls={popId}
        aria-label={buttonLabel}
        onClick={() => setOpen((v) => !v)}
      >
        {content ?? (
          <>
        <span>
          {label}
          {summary ? (
            <>
              : <span className="ga-filter-button__summary">{summary}</span>
            </>
          ) : null}
        </span>
        <span className="ga-filter-button__caret" aria-hidden="true" />
          </>
        )}
      </button>
      {/* Kept mounted while closed so an uncontrolled field keeps its text. */}
      <div
        ref={pop}
        id={popId}
        className={align === "end" ? "ga-filter-button__pop ga-filter-button__pop--end" : "ga-filter-button__pop"}
        hidden={!open}
        // A menu of links (no Done) closes when one is followed (016 T2), or when a button marked
        // `data-close` is pressed (018), and focus returns to its button (review of #549).
        onClick={done ? undefined : (e) => {
          if ((e.target as Element).closest("a, [data-close]")) close(true);
        }}
      >
        {children}
        {done ? (
          <div className="ga-filter-button__actions">
            <Button size="sm" onClick={() => close(true)}>
              Done
            </Button>
          </div>
        ) : null}
      </div>
    </div>
  );
}

/** The label of the chosen option, for a `FilterButton` summary; undefined when nothing is chosen. */
export function choiceLabel(options: { value: string; label: string }[], value: string | undefined): string | undefined {
  if (!value) return undefined;
  return options.find((o) => o.value === value)?.label ?? value;
}

/** A range for a `FilterButton` summary: "a to b", "from a", "up to b", or undefined when neither is set. */
export function rangeLabel(from: string | undefined, to: string | undefined, show: (value: string) => string = (v) => v): string | undefined {
  if (from && to) return `${show(from)} to ${show(to)}`;
  if (from) return `from ${show(from)}`;
  if (to) return `up to ${show(to)}`;
  return undefined;
}

export type FilterSelectProps = SelectFieldProps & {
  /** Text for the button when the chosen value should read differently from its option label. */
  summary?: string;
  /** A value that means "no filter" although it is not empty, such as "all". */
  unsetValue?: string;
};

/**
 * A filter button holding one select: takes the `SelectField` props, and shows the chosen
 * option on the button. An empty value, or `unsetValue`, leaves the button unset.
 */
export function FilterSelect({ summary, unsetValue, ...field }: FilterSelectProps) {
  const value = field.value === undefined || field.value === null ? "" : String(field.value);
  const shown = summary ?? (value === unsetValue ? undefined : choiceLabel(field.options, value));
  return (
    <FilterButton label={field.label} summary={shown}>
      <SelectField {...field} />
    </FilterButton>
  );
}
