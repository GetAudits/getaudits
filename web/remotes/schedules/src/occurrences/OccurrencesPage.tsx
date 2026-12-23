import {
  ColumnChooser,
  DataTable,
  EmptyState,
  ErrorPanel,
  FilterBar,
  FilterButton,
  FilterSelect,
  formatDate,
  PageHeader,
  rangeLabel,
  SearchBox,
  SelectField,
  Spinner,
  TextField,
  type Column,
  type TableQuery,
} from "@getaudits/ui-kit";
import { lazy, Suspense, useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { useSchedulesClient } from "../api/client";
import { isAbort } from "../api/errors";
import { useDepartments } from "../shared/useDepartments";
import { usePagedList } from "../shared/usePagedList";
import {
  activeFilters,
  FREQUENCY_LABEL,
  frequencyText,
  initialQuery,
  listOccurrences,
  loadFilterOptions,
  localParts,
  STATUS_LABEL,
  STATUSES,
  type FilterOptionsOut,
  type OccurrenceOut,
  type OccurrencePage,
  type OccurrenceQuery,
  type SortKey,
  type Status,
} from "./occurrencesApi";

type Col = Column<OccurrenceOut> & { locked?: boolean };

const SORTABLE: Record<string, SortKey> = {
  date: "date",
  title: "title",
  company: "company",
  location: "location",
  checklist: "checklist",
  frequency: "frequency",
  status: "status",
};

function assigneeText(o: OccurrenceOut): string {
  const names = o.assignees.map((a) => a.name || "Unknown person").join(", ");
  return `${names} (${o.mode === "each" ? "each" : "any"})`;
}

/** FR-004-19: the recorded columns, in the recorded order. */
const COLUMNS: Col[] = [
  { key: "date", header: "Date", sortable: true, locked: true, render: (o) => localParts(o.startsAt, o.timeZone).date },
  {
    key: "timeframe",
    header: "Timeframe",
    render: (o) => `${localParts(o.startsAt, o.timeZone).time} to ${localParts(o.endsAt, o.timeZone).time}`,
  },
  { key: "company", header: "Company", sortable: true, render: (o) => o.companyName },
  { key: "title", header: "Title", sortable: true, locked: true, render: (o) => o.title },
  { key: "location", header: "Location", sortable: true, render: (o) => o.locationName },
  { key: "frequency", header: "Frequency", sortable: true, render: (o) => frequencyText(o.frequency, o.interval) },
  { key: "checklist", header: "Checklist", sortable: true, render: (o) => o.checklistName },
  { key: "assignees", header: "Assignees", render: assigneeText },
  {
    key: "status",
    header: "Status",
    sortable: true,
    render: (o) => (
      <span className="ga-schedules-status">
        {STATUS_LABEL[o.status]}
        {o.locked ? ", locked" : ""}
        {o.status === "skipped" && o.skipReason ? `: ${o.skipReason}` : ""}
      </span>
    ),
  },
  { key: "started", header: "Started", render: (o) => (o.startedByName ? o.startedByName : "No") },
];

const options = (items: { id: string; name: string }[]) => items.map((i) => ({ value: i.id, label: i.name }));

export type OccurrencesPageProps = {
  /** Header actions (Add schedule, views), given by the App. */
  actions?: ReactNode;
  /** Row actions for one occurrence, given by the App (T12). */
  rowActions?: (occurrence: OccurrenceOut, reload: () => void) => ReactNode;
  /** Opens one occurrence by id, from the calendar (T13). */
  onOpenItem?: (occurrenceId: string, reload: () => void) => void;
  /** Bumped by the App after a change in the side panel, so the calendar and summary load again. */
  version?: number;
};

const VIEWS = [
  { key: "list", label: "List" },
  { key: "calendar", label: "Calendar" },
  { key: "summary", label: "Summary" },
] as const;

const CalendarView = lazy(() => import("../calendar/CalendarView").then((m) => ({ default: m.CalendarView })));
const SummaryView = lazy(() => import("../summary/SummaryView").then((m) => ({ default: m.SummaryView })));

/** The schedule occurrence list with status tabs, filters and columns (FR-004-19 to 21, 25). */
export function OccurrencesPage({ actions, rowActions, onOpenItem, version = 0 }: OccurrencesPageProps) {
  const [view, setView] = useState<(typeof VIEWS)[number]["key"]>("list");
  const client = useSchedulesClient();
  const departments = useDepartments();
  const initial = useMemo(() => initialQuery(), []);
  const load = useCallback(
    (q: OccurrenceQuery, signal: AbortSignal) => listOccurrences(client, q, signal),
    [client],
  );
  const { query, data, loading, error, reload, filter, setPage, reset } = usePagedList<
    OccurrenceOut,
    OccurrenceQuery
  >(initial, load as (q: OccurrenceQuery, s: AbortSignal) => Promise<OccurrencePage>);
  const page = data as OccurrencePage | null;
  const [choices, setChoices] = useState<FilterOptionsOut | null>(null);
  const [visible, setVisible] = useState(COLUMNS.map((c) => c.key));
  const [filterKey, setFilterKey] = useState(0);

  useEffect(() => {
    const abort = new AbortController();
    loadFilterOptions(client, abort.signal).then(setChoices, (err: unknown) => {
      // The filters still work by typing; the choices just stay empty.
      if (!isAbort(err)) setChoices(null);
    });
    return () => abort.abort();
  }, [client]);

  const set = (patch: Partial<OccurrenceQuery>) => filter(patch);
  const onTable = (t: TableQuery) => {
    const key = t.sort ? SORTABLE[t.sort.key] : undefined;
    if (key && (key !== query.sort || t.sort?.direction !== query.direction)) {
      filter({ sort: key, direction: t.sort!.direction });
      return;
    }
    setPage(t.page, t.size);
  };
  const clear = () => {
    reset();
    setFilterKey((k) => k + 1);
  };
  const counts = page?.counts;
  const all = counts ? Object.values(counts).reduce((a, b) => a + b, 0) : undefined;
  const tab = (key: Status | "", label: string, count: number | undefined) => (
    <button
      key={key || "all"}
      type="button"
      className="ga-schedules-tabs__tab"
      aria-pressed={query.status === key}
      onClick={() => set({ status: key })}
    >
      {label}
      {count === undefined ? "" : ` (${count})`}
    </button>
  );

  const moreCount = [
    query.startFrom || query.startTo,
    query.title,
    query.companyId,
    query.category,
    query.frequency,
    query.checklistId,
    query.startedBy,
    query.createdBy,
    query.reason,
  ].filter(Boolean).length;

  const filterBar = (
    <FilterBar
      activeCount={activeFilters(query)}
      onClear={clear}
      search={
        <SearchBox
          key={`search-${filterKey}`}
          label="Search title, location, checklist or assignee"
          onSearch={(text) => set({ search: text })}
        />
      }
      resultCount={view === "list" ? page?.total : undefined}
      resultLabel={(n) => `${n} ${n === 1 ? "occurrence" : "occurrences"}`}
      more={
        <>
          <TextField
            label="Starts from"
            type="time"
            value={query.startFrom}
            onChange={(e) => set({ startFrom: e.target.value })}
          />
          <TextField label="Starts by" type="time" value={query.startTo} onChange={(e) => set({ startTo: e.target.value })} />
          <TextField key={`title-${filterKey}`} label="Title" defaultValue={query.title} onBlur={(e) => set({ title: e.target.value.trim() })} />
          <SelectField
            label="Company"
            placeholder="Any company"
            value={query.companyId}
            options={options(choices?.companies ?? [])}
            onChange={(e) => set({ companyId: e.target.value })}
          />
          <SelectField
            label="Category"
            placeholder="Any category"
            value={query.category}
            options={(choices?.categories ?? []).map((c) => ({ value: c, label: c }))}
            onChange={(e) => set({ category: e.target.value })}
          />
          <SelectField
            label="Frequency"
            placeholder="Any frequency"
            value={query.frequency}
            options={Object.entries(FREQUENCY_LABEL).map(([value, label]) => ({ value, label }))}
            onChange={(e) => set({ frequency: e.target.value })}
          />
          <SelectField
            label="Checklist"
            placeholder="Any checklist"
            value={query.checklistId}
            options={options(choices?.checklists ?? [])}
            onChange={(e) => set({ checklistId: e.target.value })}
          />
          <SelectField
            label="Started by"
            placeholder="Anyone"
            value={query.startedBy}
            options={options(choices?.startedBy ?? [])}
            onChange={(e) => set({ startedBy: e.target.value })}
          />
          <SelectField
            label="Created by"
            placeholder="Anyone"
            value={query.createdBy}
            options={options(choices?.createdBy ?? [])}
            onChange={(e) => set({ createdBy: e.target.value })}
          />
          <TextField key={`reason-${filterKey}`} label="Skip reason" defaultValue={query.reason} onBlur={(e) => set({ reason: e.target.value.trim() })} />
        </>
      }
      moreCount={moreCount}
    >
      <FilterButton label="Dates" summary={rangeLabel(query.from, query.to, formatDate)}>
        <TextField label="From" type="date" value={query.from} onChange={(e) => e.target.value && set({ from: e.target.value })} />
        <TextField label="To" type="date" value={query.to} onChange={(e) => e.target.value && set({ to: e.target.value })} />
      </FilterButton>
      <FilterSelect
        label="Location"
        placeholder="Any location"
        value={query.locationId}
        options={options(choices?.locations ?? [])}
        onChange={(e) => set({ locationId: e.target.value })}
      />
      <FilterSelect
        label="Department"
        placeholder="Any department"
        value={query.departmentId}
        options={(choices?.departmentIds ?? []).map((id) => ({ value: id, label: departments.label(id) }))}
        onChange={(e) => set({ departmentId: e.target.value })}
      />
      <FilterSelect
        label="Assignee"
        placeholder="Anyone"
        value={query.assigneeId}
        options={options(choices?.assignees ?? [])}
        onChange={(e) => set({ assigneeId: e.target.value })}
      />
      <FilterSelect
        label="Started"
        placeholder="Started or not"
        value={query.started}
        options={[
          { value: "yes", label: "Started" },
          { value: "no", label: "Not started" },
        ]}
        onChange={(e) => set({ started: e.target.value as OccurrenceQuery["started"] })}
      />
      {view === "list" ? (
        <ColumnChooser
          columns={COLUMNS.map((c) => ({ key: c.key, label: c.header, locked: c.locked }))}
          visible={visible}
          onChange={setVisible}
        />
      ) : null}
    </FilterBar>
  );

  return (
    <>
      <PageHeader title="Schedules" actions={actions} />
      <div role="group" aria-label="View" className="ga-schedules-tabs">
        {VIEWS.map((v) => (
          <button key={v.key} type="button" className="ga-schedules-tabs__tab" aria-pressed={view === v.key} onClick={() => setView(v.key)}>
            {v.label}
          </button>
        ))}
      </div>
      {view !== "summary" ? (
        <div role="group" aria-label="Status" className="ga-schedules-tabs">
          {tab("", "All", all)}
          {STATUSES.map((s) => tab(s.key, s.label, counts?.[s.key]))}
        </div>
      ) : null}
      <p className="ga-schedules-about" id="about-due-soon">
        About due soon: an occurrence is due soon from its due soon lead time before it starts until its window
        (and any late start period) ends. After that it is missed unless someone started it.
      </p>
      {view === "calendar" ? (
        <Suspense fallback={<Spinner label="Loading" />}>
          {filterBar}
          <CalendarView query={query} version={version} onOpen={(item) => onOpenItem?.(item.id, reload)} />
        </Suspense>
      ) : null}
      {view === "summary" ? (
        <Suspense fallback={<Spinner label="Loading" />}>
          {filterBar}
          <SummaryView query={query} version={version} />
        </Suspense>
      ) : null}
      {view !== "list" ? null : error ? (
        <ErrorPanel title="Could not load schedules" message={error.message} code={error.code} onRetry={reload} />
      ) : (
        <DataTable
          caption="Schedule occurrences"
          columns={COLUMNS.filter((c) => visible.includes(c.key))}
          rows={page?.items ?? []}
          getRowId={(o) => o.id}
          page={query.page}
          size={query.size}
          total={page?.total ?? 0}
          sort={{ key: query.sort, direction: query.direction }}
          onChange={onTable}
          loading={loading}
          rowActions={rowActions ? (o) => rowActions(o, reload) : undefined}
          emptyState={
            <EmptyState
              title="No occurrences"
              description="Nothing is scheduled for these dates and filters. Change the dates or clear the filters."
            />
          }
          filters={filterBar}
        />
      )}
    </>
  );
}
