import { DataTable, EmptyState, ErrorPanel, FilterBar, SearchBox, type Column } from "@getaudits/ui-kit";
import type { ReactNode } from "react";
import type { PagedList, PagedQuery } from "./usePagedList";

export type ListQuery = PagedQuery & { search: string };

export type PagedTableProps<T, Q extends ListQuery> = {
  /** Names the table, for example "Customers". */
  caption: string;
  list: PagedList<T, Q>;
  columns: Column<T>[];
  rowId: (row: T) => string;
  rowName?: (row: T) => string;
  /** Leave out for a list with nothing to search. */
  search?: string;
  filters?: ReactNode;
  empty: { title: string; description?: string };
  rowActions?: (row: T) => ReactNode;
};

/** A server-paged list with its search and filters: the frame every list here shares. */
export function PagedTable<T, Q extends ListQuery>({ caption, list, columns, rowId, rowName, search, filters, empty, rowActions }: PagedTableProps<T, Q>) {
  if (list.error) return <ErrorPanel title={`Could not load ${caption.toLowerCase()}`} message={list.error.message} onRetry={list.reload} />;
  const searching = list.query.search !== "";
  return (
    <DataTable
      caption={caption}
      columns={columns}
      rows={list.data?.items ?? []}
      getRowId={rowId}
      rowName={rowName}
      rowActions={rowActions}
      page={list.query.page}
      size={list.query.size}
      total={list.data?.total ?? 0}
      loading={list.loading}
      onChange={(q) => list.setPage(q.page, q.size)}
      filters={
        search || filters ? (
          <FilterBar search={search ? <SearchBox label={search} defaultValue={list.query.search} onSearch={(text) => list.filter({ search: text } as Partial<Omit<Q, "page" | "size">>)} /> : undefined}>
            {filters}
          </FilterBar>
        ) : undefined
      }
      emptyState={searching ? <EmptyState title="Nothing matches" description="Try fewer or different words." /> : <EmptyState {...empty} />}
    />
  );
}
