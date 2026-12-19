import { DataTable, DateTimeText, EmptyState, ErrorPanel, FilterBar, PageHeader, SearchBox, type Column } from "@getaudits/ui-kit";
import { useCallback, useState, type ReactNode } from "react";
import { useSchedulesClient } from "../api/client";
import { frequencyText } from "../occurrences/occurrencesApi";
import { usePagedList } from "../shared/usePagedList";
import { listSchedules, type ScheduleOut, type ScheduleQuery } from "./schedulesApi";

const QUERY: ScheduleQuery = { page: 1, size: 25, search: "", status: "archived" };
const LOCAL_ZONE = Intl.DateTimeFormat().resolvedOptions().timeZone;

const COLUMNS: Column<ScheduleOut>[] = [
  { key: "title", header: "Title", render: (s) => s.title },
  { key: "company", header: "Company", render: (s) => s.companyName },
  { key: "frequency", header: "Frequency", render: (s) => frequencyText(s.rule.kind, s.rule.interval ?? 1) },
  { key: "locations", header: "Locations", render: (s) => (s.resolved.locations ?? []).map((l) => l.name).join(", ") },
  { key: "checklists", header: "Checklists", render: (s) => (s.resolved.checklists ?? []).map((c) => c.name).join(", ") },
  { key: "updated", header: "Archived", render: (s) => <DateTimeText value={s.updatedAt} timeZone={LOCAL_ZONE} /> },
];

export type ArchivedSchedulesPageProps = {
  actions?: ReactNode;
  /** Row actions (Restore, View), given by the App (T12). */
  rowActions?: (schedule: ScheduleOut, reload: () => void) => ReactNode;
};

/** Archived schedules, listed apart from the occurrence list (FR-004-24). */
export function ArchivedSchedulesPage({ actions, rowActions }: ArchivedSchedulesPageProps) {
  const client = useSchedulesClient();
  const load = useCallback((q: ScheduleQuery, signal: AbortSignal) => listSchedules(client, q, signal), [client]);
  const { query, data, loading, error, reload, filter, setPage, reset } = usePagedList(QUERY, load);
  const [searchKey, setSearchKey] = useState(0);
  return (
    <>
      <PageHeader title="Archived schedules" actions={actions} />
      {error ? (
        <ErrorPanel title="Could not load archived schedules" message={error.message} code={error.code} onRetry={reload} />
      ) : (
        <DataTable
          caption="Archived schedules"
          columns={COLUMNS}
          rows={data?.items ?? []}
          getRowId={(s) => s.id}
          page={query.page}
          size={query.size}
          total={data?.total ?? 0}
          onChange={(t) => setPage(t.page, t.size)}
          loading={loading}
          rowActions={rowActions ? (s) => rowActions(s, reload) : undefined}
          emptyState={<EmptyState title="No archived schedules" />}
          filters={
            <FilterBar
              activeCount={query.search ? 1 : 0}
              onClear={() => {
                reset();
                setSearchKey((k) => k + 1);
              }}
            >
              <SearchBox key={searchKey} label="Search titles" onSearch={(text) => filter({ search: text })} />
            </FilterBar>
          }
        />
      )}
    </>
  );
}
