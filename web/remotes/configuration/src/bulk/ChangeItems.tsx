import { DataTable, EmptyState, ErrorPanel, Status, Switch, type Column, type StatusTone } from "@getaudits/ui-kit";
import { useCallback } from "react";
import { usePlatformClient } from "../api/client";
import { usePagedList } from "../shared/usePagedList";
import { listItems, type BulkChangeOut, type BulkItemOut, type ItemState } from "./bulkApi";
import "./bulk.css";

const STATE: Record<ItemState, { label: string; tone?: StatusTone }> = {
  ready: { label: "Will change", tone: "run" },
  changed: { label: "Changed", tone: "ok" },
  undone: { label: "Put back" },
  same: { label: "No change" },
  refused: { label: "Cannot change", tone: "bad" },
  skipped: { label: "Left alone", tone: "wait" },
  kept: { label: "Not put back", tone: "wait" },
};
const ORDER = Object.keys(STATE) as ItemState[];

const FIELD: Record<BulkItemOut["fields"][number]["field"], string> = {
  tags: "Tags",
  hierarchy: "Hierarchy",
  timeZone: "Time zone",
  role: "Role",
  licence: "Licence",
  reportsTo: "Reports to",
  locations: "Responsible for",
};

const values = (item: BulkItemOut, side: "before" | "after") =>
  item.fields.length ? (
    <dl className="ga-change">
      {item.fields.map((f) => (
        <div key={f.field}>
          <dt>{FIELD[f.field]}</dt>
          <dd>{f[side] || "None"}</dd>
        </div>
      ))}
    </dl>
  ) : (
    ""
  );

const COLUMNS: Column<BulkItemOut>[] = [
  { key: "name", header: "Name" },
  { key: "now", header: "Before", render: (i) => values(i, "before") },
  { key: "after", header: "After", render: (i) => values(i, "after") },
  {
    key: "state",
    header: "Result",
    render: (i) => (
      <>
        <Status tone={STATE[i.state].tone}>{STATE[i.state].label}</Status>
        {i.reason ? <span className="ga-sub">{i.reason}</span> : null}
      </>
    ),
  },
];

/** How many of each result, then every record with its values before and after (FR-032-03, 08). */
export function ChangeItems({ change }: { change: BulkChangeOut }) {
  // Saving and undoing give the records new results, so the list starts again: a result chosen
  // before would match none of them.
  return <Items key={`${change.id} ${change.appliedAt} ${change.undoneAt}`} change={change} />;
}

function Items({ change }: { change: BulkChangeOut }) {
  const client = usePlatformClient();
  const { id } = change;
  const load = useCallback(
    (q: { state: ItemState | ""; page: number; size: number }, signal: AbortSignal) => listItems(client, id, q, signal),
    [client, id],
  );
  const { query, data, loading, error, reload, filter, setPage } = usePagedList(FIRST, load);
  const present = ORDER.filter((s) => change.counts[s]);
  return (
    <>
      <dl className="ga-change-counts">
        {present.map((s) => (
          <div key={s}>
            <dt>{STATE[s].label}</dt>
            <dd>{change.counts[s]}</dd>
          </div>
        ))}
      </dl>
      {error ? (
        <ErrorPanel title="Could not load the records" message={error.message} onRetry={reload} />
      ) : (
        <DataTable
          caption="Records in this change"
          views={false}
          columns={COLUMNS}
          rows={data?.items ?? []}
          getRowId={(i) => i.id}
          page={query.page}
          size={query.size}
          total={data?.total ?? 0}
          loading={loading}
          onChange={({ page, size }) => setPage(page, size)}
          emptyState={<EmptyState title="No records" />}
          filters={
            present.length > 1 ? (
              <Switch
                label="Result"
                options={[{ value: "", label: "All" }, ...present.map((s) => ({ value: s, label: STATE[s].label }))]}
                value={query.state}
                onChange={(state) => filter({ state: state as ItemState | "" })}
              />
            ) : undefined
          }
        />
      )}
    </>
  );
}

const FIRST: { state: ItemState | ""; page: number; size: number } = { state: "", page: 1, size: 20 };
