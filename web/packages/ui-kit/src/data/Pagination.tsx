import { useEffect, useId, useRef } from "react";
import { Button } from "../forms/Button";

export const DEFAULT_PAGE_SIZES = [10, 20, 50, 100];

export type PaginationProps = {
  /** Current page, from 1. */
  page: number;
  size: number;
  total: number;
  /** Called with the new page and size; a size change goes back to page 1. */
  onChange: (page: number, size: number) => void;
  sizeOptions?: number[];
  label?: string;
  disabled?: boolean;
};

export function totalPages(total: number, size: number): number {
  return size > 0 ? Math.ceil(total / size) : 0;
}

/** Server paging controls: first, previous, next, last, a page size select and a summary. */
export function Pagination({
  page,
  size,
  total,
  onChange,
  sizeOptions = DEFAULT_PAGE_SIZES,
  label = "Pagination",
  disabled = false,
}: PaginationProps) {
  const sizeId = useId();
  const pages = totalPages(total, size);
  const first = (page - 1) * size + 1;
  const last = Math.min(page * size, total);
  const atStart = page <= 1;
  const atEnd = page >= pages;
  const sizes = sizeOptions.includes(size) ? sizeOptions : [...sizeOptions, size].sort((a, b) => a - b);

  // Records archived or filtered away can leave the page past the end: go to the last one there is.
  const change = useRef(onChange);
  change.current = onChange;
  const beyond = !disabled && total > 0 && page > pages;
  useEffect(() => {
    if (beyond) change.current(pages, size);
  }, [beyond, pages, size]);

  // Everything fits on the shortest page: nothing to page through or size (014 T4, 023).
  if (total <= Math.min(...sizeOptions, size)) return null;
  return (
    <nav className="ga-pagination" aria-label={label}>
      <p className="ga-pagination__summary" aria-live="polite">
        {`Showing ${first} to ${last} of ${total}`}
      </p>
      <div className="ga-pagination__size">
        <label htmlFor={sizeId}>Rows per page</label>
        <select
          id={sizeId}
          className="ga-input ga-select"
          value={size}
          disabled={disabled}
          onChange={(e) => onChange(1, Number(e.target.value))}
        >
          {sizes.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
      </div>
      {/* One page has nowhere to go: buttons that can never work look broken. */}
      {pages > 1 ? (
        <div className="ga-pagination__pages">
          <Button size="sm" disabled={disabled || atStart} onClick={() => onChange(1, size)}>
            First
          </Button>
          <Button
            size="sm"
            disabled={disabled || atStart}
            onClick={() => onChange(page - 1, size)}
          >
            Previous
          </Button>
          <span className="ga-pagination__position">
            Page {page} of {pages}
          </span>
          <Button size="sm" disabled={disabled || atEnd} onClick={() => onChange(page + 1, size)}>
            Next
          </Button>
          <Button size="sm" disabled={disabled || atEnd} onClick={() => onChange(pages, size)}>
            Last
          </Button>
        </div>
      ) : null}
    </nav>
  );
}
