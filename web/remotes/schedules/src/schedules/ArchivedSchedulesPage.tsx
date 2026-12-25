import {
  Button,
  DataTable,
  DateTimeText,
  EmptyState,
  ErrorPanel,
  FilterBar,
  PageHeader,
  SearchBox,
  useToast,
  type Column,
} from "@getaudits/ui-kit";
import { Link } from "react-router";
import { problemOf } from "../api/errors";
import { restoreSchedule } from "../occurrences/actionsApi";
import { useCallback, useState, type ReactNode } from "react";
import { useSchedulesClient } from "../api/client";
import { frequencyText } from "../occurrences/occurrencesApi";
import { usePagedList } from "../shared/usePagedList";
import { listSchedules, type ScheduleOut, type ScheduleQuery } from "./schedulesApi";

const QUERY: ScheduleQuery = { page: 1, size: 25, search: "", status: "archived" };
const LOCAL_ZONE = Intl.DateTimeFormat().resolvedOptions().timeZone;

const COLUMNS: Column<ScheduleOut>[] = [
  { key: "company", header: "Company", render: (s) => s.companyName },
  { key: "frequency", header: "Frequency", render: (s) => frequencyText(s.rule.kind, s.rule.interval ?? 1) },
  { key: "locations", header: "Locations", render: (s) => (s.resolved.locations ?? []).map((l) => l.name).join(", ") },
  { key: "checklists", header: "Checklists", render: (s) => (s.resolved.checklists ?? []).map((c) => c.name).join(", ") },
  { key: "updated", header: "Archived", render: (s) => <DateTimeText value={s.updatedAt} timeZone={LOCAL_ZONE} /> },
];

export type ArchivedSchedulesPageProps = {
  actions?: ReactNode;
  /** The module's root path, for links to each schedule. */
  root: string;
  /** Shows Restore on each row (`schedule:portal:archive`). */
  canRestore: boolean;
};

function RestoreButton({ schedule, reload }: { schedule: ScheduleOut; reload: () => void }) {
  const client = useSchedulesClient();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const restore = async () => {
    setBusy(true);
    try {
      await restoreSchedule(client, schedule.id);
      toast.show({ message: "Schedule restored", tone: "success" });
      reload();
    } catch (err) {
      toast.show({ message: problemOf(err).message, tone: "error" });
      setBusy(false);
    }
  };
  return (
    <Button variant="secondary" size="sm" aria-label={`Restore ${schedule.title}`} onClick={() => void restore()} loading={busy}>
      Restore
    </Button>
  );
}

/** Archived schedules, listed apart from the occurrence list (FR-004-24). */
export function ArchivedSchedulesPage({ actions, root, canRestore }: ArchivedSchedulesPageProps) {
  const client = useSchedulesClient();
  const load = useCallback((q: ScheduleQuery, signal: AbortSignal) => listSchedules(client, q, signal), [client]);
  const { query, data, loading, error, reload, filter, setPage, reset } = usePagedList(QUERY, load);
  const [searchKey, setSearchKey] = useState(0);
  return (
    <>
      <PageHeader title="Archived schedules" description="These schedules start no audits. Restore one to use it again." actions={actions} />
      {error ? (
        <ErrorPanel title="Could not load archived schedules" message={error.message} code={error.code} onRetry={reload} />
      ) : (
        <DataTable
          caption="Archived schedules"
          columns={[{ key: "title", header: "Title", render: (s) => <Link to={`${root}${s.id}`}>{s.title}</Link> }, ...COLUMNS]}
          rows={data?.items ?? []}
          getRowId={(s) => s.id}
          page={query.page}
          size={query.size}
          total={data?.total ?? 0}
          onChange={(t) => setPage(t.page, t.size)}
          loading={loading}
          rowActions={canRestore ? (s) => <RestoreButton schedule={s} reload={reload} /> : undefined}
          emptyState={<EmptyState title="No archived schedules" />}
          filters={
            <FilterBar
              resultCount={data?.total}
              resultLabel={(n) => `${n} ${n === 1 ? "schedule" : "schedules"}`}
              activeCount={query.search ? 1 : 0}
              onClear={() => {
                reset();
                setSearchKey((k) => k + 1);
              }}
              search={
                <SearchBox key={searchKey} label="Search titles" onSearch={(text) => filter({ search: text })} />
              }
            >
            </FilterBar>
          }
        />
      )}
    </>
  );
}
