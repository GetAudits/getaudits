import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { NARROW_QUERY, useMediaQuery } from "../layout/useMediaQuery";
import { Skeleton } from "../states/states";
import { cx } from "../util";
import { Pagination } from "./Pagination";
import { flatActions, RowMenu } from "./RowMenu";
import { SortMenu } from "./SortMenu";
import { useListView, ViewSwitch } from "./ViewSwitch";

export type SortDirection = "asc" | "desc";
export type SortState = { key: string; direction: SortDirection } | null;
export type TableQuery = { page: number; size: number; sort: SortState };

export type Column<T> = {
  key: string;
  header: string;
  /** Cell content; defaults to `String(row[key])`. */
  render?: (row: T) => ReactNode;
  sortable?: boolean;
  align?: "start" | "end";
  /** Keeps a number, code or date on one line. */
  nowrap?: boolean;
};

export type DataTableProps<T> = {
  /** Accessible name of the table, for example "Companies". */
  caption: string;
  columns: Column<T>[];
  rows: T[];
  getRowId: (row: T) => string;
  /** Where the rows sit in the whole list. Leave all four out when `rows` is the whole list. */
  page?: number;
  size?: number;
  total?: number;
  sort?: SortState;
  /** One callback for paging and sorting; the caller runs the server query. */
  onChange?: (query: TableQuery) => void;
  /** Filter controls shown above the table, usually a FilterBar. */
  filters?: ReactNode;
  loading?: boolean;
  emptyState?: ReactNode;
  /** The row's buttons and links. One stays as it is; two or more go into a "..." menu (023). */
  rowActions?: (row: T) => ReactNode;
  /** Names the row in its menu, "Actions for <name>"; defaults to the row's name or title. */
  rowName?: (row: T) => string;
  /** Keeps two or more actions side by side, for a decision such as Approve or Refuse. */
  inlineActions?: boolean;
  sizeOptions?: number[];
  /** Below 48rem of its own width, rows show as cards (018 FR-018-06). Default on. */
  stack?: boolean;
  /** Offers the rows as a list or as a grid of cards, remembered per caption (023). Default on. */
  views?: boolean;
};

/** True while the element is wider inside than its box, so it scrolls sideways. Watches its size
 * and its first child (the table), which grow with the rows (014 T4). */
function useScrollsSideways<E extends HTMLElement>() {
  const ref = useRef<E>(null);
  const [scrolls, setScrolls] = useState(false);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const check = () => setScrolls(el.scrollWidth > el.clientWidth + 1);
    check();
    if (typeof ResizeObserver === "undefined") {
      window.addEventListener("resize", check);
      return () => window.removeEventListener("resize", check);
    }
    const observer = new ResizeObserver(check);
    observer.observe(el);
    if (el.firstElementChild) observer.observe(el.firstElementChild);
    return () => observer.disconnect();
  }, []);
  return [ref, scrolls] as const;
}

function nextSort(current: SortState | undefined, key: string): SortState {
  if (current?.key !== key) return { key, direction: "asc" };
  return { key, direction: current.direction === "asc" ? "desc" : "asc" };
}

function ariaSort(sort: SortState | undefined, key: string): "ascending" | "descending" | "none" {
  if (sort?.key !== key) return "none";
  return sort.direction === "asc" ? "ascending" : "descending";
}

function nameOf(row: unknown): string {
  const { name, title } = row as { name?: unknown; title?: unknown };
  return String(name ?? title ?? "this row");
}

/**
 * Controlled, server-paged table. It never sorts or slices `rows` itself: every change goes to
 * `onChange`, and a sort change goes back to page 1.
 */
export function DataTable<T>({
  caption,
  columns,
  rows,
  getRowId,
  page = 1,
  size = 20,
  total = 0,
  sort = null,
  onChange,
  filters,
  loading = false,
  emptyState,
  rowActions,
  rowName = nameOf,
  inlineActions = false,
  stack = true,
  sizeOptions,
  views = true,
}: DataTableProps<T>) {
  const [view, setView] = useListView(caption);
  const grid = views && view === "grid";
  const [scrollRef, scrolls] = useScrollsSideways<HTMLDivElement>();
  const actionsOf = (row: T) => {
    const items = flatActions(rowActions!(row));
    return inlineActions || items.length < 2 ? items : <RowMenu label={`Actions for ${rowName(row)}`} items={items} />;
  };
  const sortable = columns.filter((c) => c.sortable);
  // On a phone the rows are cards, so one control sets the order instead of a row of headings (029).
  const phone = useMediaQuery(NARROW_QUERY) && stack && sortable.length > 0;
  const colCount = columns.length + (rowActions ? 1 : 0);
  return (
    <div className={cx("ga-data-table", stack && "ga-data-table--stack", grid && "ga-data-table--grid")}>
      {/* The filters keep their place in the tree whatever the rows do, so typing is never lost. */}
      <div className="ga-data-table__bar">
        <div className="ga-data-table__filters">{filters}</div>
        {phone && rows.length > 0 ? (
          <SortMenu columns={sortable} sort={sort} disabled={loading} onChange={(next) => onChange?.({ page: 1, size, sort: next })} />
        ) : null}
        {views && rows.length > 0 ? <ViewSwitch view={view} onChange={setView} /> : null}
      </div>
      {/* A table wider than its box is a named region a keyboard user can reach to scroll it. */}
      <div
        ref={scrollRef}
        className="ga-data-table__scroll"
        role={scrolls ? "region" : undefined}
        aria-label={scrolls ? caption : undefined}
        tabIndex={scrolls ? 0 : undefined}
      >
        <table className="ga-table" aria-busy={loading || undefined}>
          <caption className="ga-visually-hidden">{caption}</caption>
          <thead>
            <tr>
              {columns.map((col) => (
                <th
                  key={col.key}
                  scope="col"
                  className={cx(col.align === "end" && "ga-table__cell--end")}
                  aria-sort={col.sortable ? ariaSort(sort, col.key) : undefined}
                >
                  {col.sortable && !phone ? (
                    <button
                      type="button"
                      className="ga-table__sort"
                      onClick={() => onChange?.({ page: 1, size, sort: nextSort(sort, col.key) })}
                    >
                      {col.header}
                      <span aria-hidden="true" className="ga-table__sort-icon">
                        {sort?.key === col.key ? (sort.direction === "asc" ? "▲" : "▼") : "↕"}
                      </span>
                    </button>
                  ) : (
                    col.header
                  )}
                </th>
              ))}
              {rowActions ? (
                <th scope="col" className="ga-table__cell--end">
                  <span className="ga-visually-hidden">Actions</span>
                </th>
              ) : null}
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 && !loading ? (
              <tr>
                <td colSpan={colCount}>{emptyState ?? "No results"}</td>
              </tr>
            ) : (
              rows.map((row) => (
                <tr key={getRowId(row)}>
                  {columns.map((col) => (
                    <td key={col.key} className={cx(col.align === "end" && "ga-table__cell--end", col.nowrap && "ga-table__cell--nowrap")} data-label={col.header}>
                      {col.render
                        ? col.render(row)
                        : String((row as Record<string, unknown>)[col.key] ?? "")}
                    </td>
                  ))}
                  {rowActions ? <td className="ga-table__cell--end" data-label="Actions">{actionsOf(row)}</td> : null}
                </tr>
              ))
            )}
          </tbody>
        </table>
        {loading ? (
          // First load: rows shaped like the table. A refresh keeps the rows, dimmed (014 T13).
          rows.length === 0 ? (
            <Skeleton label={`Loading ${caption.toLowerCase()}`} shape="table" columns={Math.min(colCount, 6)} />
          ) : (
            <span className="ga-visually-hidden" role="status">{`Loading ${caption.toLowerCase()}`}</span>
          )
        ) : null}
      </div>
      {onChange ? (
        <Pagination
          page={page}
          size={size}
          total={total}
          sizeOptions={sizeOptions}
          disabled={loading}
          label={`${caption} pages`}
          onChange={(p, s) => onChange({ page: p, size: s, sort })}
        />
      ) : null}
    </div>
  );
}
