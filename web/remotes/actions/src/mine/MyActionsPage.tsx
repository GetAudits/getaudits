import { DataTable, ErrorPanel, EmptyState, PageHeader, SearchBox, type Column, type TableQuery } from "@getaudits/ui-kit";
import { useCallback, useMemo } from "react";
import { Link } from "react-router";
import { useActionsClient } from "../api/client";
import type { ActionOut } from "../api/generated/actions/types.gen";
import { PAGE_SIZES, STATUS_LABEL } from "../list/actionsApi";
import { Tabs } from "@getaudits/ui-kit";
import { timeText } from "../shared/timeText";
import { usePagedList } from "../shared/usePagedList";
import { INITIAL_MINE, listMine, MINE_TABS, type MineQuery } from "./myActionsApi";

/** My actions: the caller's assigned actions in tabs To do and Closed (FR-006-18). */
export function MyActionsPage({ root }: { root: string }) {
  const client = useActionsClient();
  const load = useCallback((q: MineQuery, signal: AbortSignal) => listMine(client, q, signal), [client]);
  const { query, data, loading, error, reload, filter, setPage } = usePagedList(INITIAL_MINE, load);

  const columns = useMemo<Column<ActionOut>[]>(
    () => [
      { key: "number", nowrap: true, header: "Action no.", render: (a) => <Link to={`${root}${a.id}`}>{a.number}</Link> },
      { key: "title", header: "Title", render: (a) => a.title },
      {
        key: "status",
        header: "Status",
        render: (a) => (
          <span className={`ga-actions-status ga-actions-status--${a.status}`}>
            {STATUS_LABEL[a.status]}
            {a.overdue ? <strong className="ga-actions-overdue"> (Overdue)</strong> : null}
          </span>
        ),
      },
      { key: "priority", header: "Priority", render: (a) => a.priority?.label ?? "None" },
      query.tab === "todo"
        ? { key: "dueAt", header: "Due", render: (a) => timeText(a.dueAt, a.timeZone) }
        : { key: "closedAt", header: "Closed", render: (a) => timeText(a.closedAt, a.timeZone) },
      { key: "locationName", header: "Location", render: (a) => a.locationName },
    ],
    [root, query.tab],
  );

  function onTable(t: TableQuery) {
    setPage(t.page, t.size);
  }

  return (
    <>
      <PageHeader title="My actions" />
      <Tabs label="My actions" idPrefix="mine" tabs={MINE_TABS} value={query.tab} onChange={(tab) => filter({ tab })} />
      <div id="mine-panel" role="tabpanel" aria-labelledby={`mine-tab-${query.tab}`}>
        <SearchBox
          label="Search my actions"
          placeholder="Action number, title, checklist, question or location"
          onSearch={(search) => filter({ search })}
        />
        {error ? (
          <ErrorPanel title="Could not load your actions" message={error.message} code={error.code} onRetry={reload} />
        ) : (
          <DataTable
            caption={query.tab === "todo" ? "My actions to do" : "My closed actions"}
            columns={columns}
            rows={data?.items ?? []}
            getRowId={(a) => a.id}
            page={query.page}
            size={query.size}
            total={data?.total ?? 0}
            sizeOptions={PAGE_SIZES}
            onChange={onTable}
            loading={loading}
            emptyState={
              <EmptyState
                title={query.search ? "No actions match the search" : query.tab === "todo" ? "Nothing to do" : "No closed actions"}
                description={query.tab === "todo" && !query.search ? "Actions assigned to you appear here." : undefined}
              />
            }
          />
        )}
      </div>
    </>
  );
}
