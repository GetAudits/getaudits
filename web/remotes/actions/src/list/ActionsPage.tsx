import { useCan } from "@getaudits/host-contract";
import { Button, Checkbox, ColumnChooser, DataTable, EmptyState, ErrorPanel, FilterBar, FilterButton, choiceLabel, formatDate, PageHeader, rangeLabel, SearchBox, SelectField, TextField, useToast, type Column, type TableQuery } from "@getaudits/ui-kit";
import { timeText } from "../shared/timeText";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router";
import { useActionsClient } from "../api/client";
import { isAbort, problemOf, unwrap } from "../api/errors";
import { restoreApiActionsActionsActionIdRestorePost } from "../api/generated/actions/sdk.gen";
import { ACTIONS } from "../features";
import { SavedViews } from "../shared/SavedViews";
import { APPROVAL_LABEL } from "../shared/approval";
import { useDepartments } from "../shared/useDepartments";
import { usePagedList } from "../shared/usePagedList";
import {
  ASSIGNMENT_LABEL,
  chips,
  exportCsv,
  initialQuery,
  isoDate,
  listActions,
  loadFilterOptions,
  loadOverview,
  overviewKey,
  PAGE_SIZES,
  REPEAT_LABEL,
  saveFile,
  SOURCE_LABEL,
  STATUS_LABEL,
  viewFilters,
  type ActionOut,
  type ActionQuery,
  type ChipKey,
  type FilterOptionsOut,
  type OverviewOut,
  type PageActionOut,
  type SortKey,
  type StatusFilter,
  type ViewFilters,
} from "./actionsApi";

/** Column keys match the service's export columns, so Export holds what the table shows. */
type Col = Column<ActionOut> & { locked?: boolean; exportable?: boolean };

const SORTABLE: Record<string, SortKey> = {
  number: "number",
  title: "title",
  status: "status",
  priority: "priority",
  dueAt: "dueAt",
  locationName: "locationName",
  checklistName: "checklistName",
  raisedAt: "raisedAt",
  closedAt: "closedAt",
};
const SORT_COLUMN = Object.fromEntries(Object.entries(SORTABLE).map(([col, key]) => [key, col])) as Record<
  SortKey,
  string
>;

/** Shown by default; the column chooser adds the rest. */
const DEFAULT_COLUMNS = ["number", "title", "status", "priority", "dueAt", "locationName", "assignees", "raisedAt"];

const OVERVIEW: { key: keyof OverviewOut; status: StatusFilter | ""; label: string }[] = [
  { key: "all", status: "", label: "All" },
  { key: "open", status: "open", label: "Open" },
  { key: "inProgress", status: "in_progress", label: "In progress" },
  { key: "submitted", status: "submitted", label: "Submitted" },
  { key: "rejected", status: "rejected", label: "Rejected" },
  { key: "closed", status: "closed", label: "Closed" },
  { key: "overdue", status: "overdue", label: "Overdue" },
];

function dateText(iso: string | null | undefined): string {
  if (!iso) return "None";
  return formatDate(iso);
}

const options = (items: { id: string; name: string }[]) => items.map((i) => ({ value: i.id, label: i.name }));
const plain = (items: string[]) => items.map((v) => ({ value: v, label: v }));

/** What a saved view keeps: the filters, the visible columns and the sort. */
type ViewQuery = ViewFilters & { columns: string[] };

export type ActionsPageProps = {
  /** The module root, for example "/actions/", for links to one action. */
  root: string;
  /** Header actions (Create action), given by the App. */
  actions?: ReactNode;
  /** A question to filter on, from a link on an audit (FR-006-19). */
  questionId?: string;
};

/**
 * Manage actions (FR-006-16, 30): server-paged list with search, filters, chips, the overview
 * counts by status, Assignment and Repeat toggles, archived actions, a column chooser, sorting,
 * saved views and CSV export of exactly the filtered rows.
 */
export function ActionsPage({ root, actions, questionId = "" }: ActionsPageProps) {
  const client = useActionsClient();
  const toast = useToast();
  const canRestore = useCan(ACTIONS.archive);
  const departments = useDepartments();
  const initial = useMemo(() => initialQuery(questionId), [questionId]);
  const load = useCallback(
    (q: ActionQuery, signal: AbortSignal) => listActions(client, q, signal),
    [client],
  );
  const { query, data, loading, error, reload, filter, setPage, reset } = usePagedList<ActionOut, ActionQuery>(
    initial,
    load as (q: ActionQuery, s: AbortSignal) => Promise<PageActionOut>,
  );
  const page = data as PageActionOut | null;
  const [choices, setChoices] = useState<FilterOptionsOut | null>(null);
  const [overview, setOverview] = useState<OverviewOut | null>(null);
  const [filterKey, setFilterKey] = useState(0);
  const [restoring, setRestoring] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);

  useEffect(() => {
    const abort = new AbortController();
    loadFilterOptions(client, abort.signal).then(setChoices, (err: unknown) => {
      // The list still works; the dropdowns just stay empty.
      if (!isAbort(err)) setChoices(null);
    });
    return () => abort.abort();
  }, [client]);

  // The overview follows every filter but status, and reloads with the list.
  // Kept in a ref so the effect below runs on the filters it counts (and each reload), not on paging.
  const countKey = overviewKey(query);
  const latest = useRef(query);
  latest.current = query;
  useEffect(() => {
    const abort = new AbortController();
    loadOverview(client, latest.current, abort.signal).then(setOverview, (err: unknown) => {
      if (!isAbort(err)) setOverview(null);
    });
    return () => abort.abort();
  }, [client, countKey, page]);

  const names = useMemo(() => {
    const lookup = (items: { id: string; name: string }[] | undefined, fallback: string) => {
      const map = new Map((items ?? []).map((i) => [i.id, i.name]));
      return (id: string) => map.get(id) ?? fallback;
    };
    return {
      company: lookup(choices?.companies, "Unknown company"),
      checklist: lookup(choices?.checklists, "Unknown checklist"),
      location: lookup(choices?.locations, "Unknown location"),
      assignee: lookup(choices?.assignees, "Unknown person"),
      department: departments.label,
    };
  }, [choices, departments.label]);

  const columns: Col[] = useMemo(
    () => [
      {
        key: "number",
        header: "Action no.",
        sortable: true,
        locked: true,
        render: (a) => <Link to={`${root}${a.id}`}>{a.number}</Link>,
      },
      { key: "title", header: "Title", sortable: true, locked: true, render: (a) => a.title },
      {
        key: "status",
        header: "Status",
        sortable: true,
        render: (a) => (
          <span className={`ga-actions-status ga-actions-status--${a.status}`}>
            {STATUS_LABEL[a.status]}
            {a.approvalStatus === "pending" ? `, ${APPROVAL_LABEL.pending.toLowerCase()}` : null}
            {a.overdue ? <strong className="ga-actions-overdue"> (Overdue)</strong> : null}
          </span>
        ),
      },
      { key: "priority", header: "Priority", sortable: true, render: (a) => a.priority?.label ?? "None" },
      { key: "dueAt", header: "Due", sortable: true, render: (a) => timeText(a.dueAt, a.timeZone) },
      { key: "locationName", header: "Location", sortable: true, render: (a) => a.locationName },
      {
        key: "assignees",
        header: "Assignees",
        render: (a) => (a.assignees.length ? a.assignees.map((p) => p.name).join(", ") : "Nobody"),
      },
      { key: "raisedAt", header: "Raised", sortable: true, render: (a) => timeText(a.raisedAt, a.timeZone) },
      { key: "raisedByName", header: "Raised by", render: (a) => a.raisedByName },
      { key: "actionType", header: "Action type", render: (a) => a.actionType },
      { key: "source", header: "Source", render: (a) => SOURCE_LABEL[a.source] },
      { key: "companyName", header: "Company", render: (a) => a.companyName },
      { key: "checklistName", header: "Checklist", sortable: true, render: (a) => a.checklistName ?? "None" },
      { key: "questionText", header: "Question", render: (a) => a.questionText ?? "None" },
      { key: "reportNo", header: "Report no.", render: (a) => a.reportNo ?? "None" },
      { key: "auditDate", header: "Audit date", render: (a) => dateText(a.auditDate) },
      {
        key: "department",
        header: "Department",
        exportable: false,
        render: (a) => (a.departmentIds.length ? a.departmentIds.map((id) => departments.label(id)).join(", ") : "None"),
      },
      { key: "repeat", header: "Repeat", render: (a) => (a.repeatOf ? "Yes" : "No") },
      { key: "closedAt", header: "Closed", sortable: true, render: (a) => timeText(a.closedAt, a.timeZone) },
    ],
    [departments, root],
  );
  const [visible, setVisible] = useState<string[]>(DEFAULT_COLUMNS);

  const set = (patch: Partial<ActionQuery>) => filter(patch);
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
  const removeChip = (key: ChipKey) => {
    set({ [key]: "" } as Partial<ActionQuery>);
    if (key === "search") setFilterKey((k) => k + 1);
  };
  const restore = async (row: ActionOut) => {
    setRestoring(row.id);
    try {
      await unwrap(restoreApiActionsActionsActionIdRestorePost({ client, path: { action_id: row.id } }));
      toast.show({ tone: "success", message: `${row.number} restored` });
      reload();
    } catch (err) {
      toast.show({ tone: "error", message: problemOf(err).message });
    } finally {
      setRestoring(null);
    }
  };
  const exportRows = async () => {
    setExporting(true);
    try {
      const keys = columns.filter((c) => visible.includes(c.key) && c.exportable !== false).map((c) => c.key);
      const text = await exportCsv(client, query, keys);
      saveFile(`actions-${isoDate(new Date())}.csv`, text);
    } catch (err) {
      const problem = problemOf(err);
      const message =
        problem.code === "too_many_rows" ? "Too many actions to export at once. Narrow the filters and try again." : problem.message;
      toast.show({ tone: "error", message });
    } finally {
      setExporting(false);
    }
  };

  const viewQuery: ViewQuery = { ...viewFilters(query), columns: visible };
  const applyView = (saved: Partial<ViewQuery>) => {
    const { columns: shown, ...rest } = saved;
    filter({ ...initialQuery(), ...rest } as Partial<ActionQuery>);
    if (Array.isArray(shown)) {
      const known = new Set(columns.map((c) => c.key));
      setVisible(columns.filter((c) => c.locked || (shown.includes(c.key) && known.has(c.key))).map((c) => c.key));
    }
    setFilterKey((k) => k + 1);
  };

  const active = chips(query, names);

  const statusOptions = Object.entries(STATUS_LABEL).map(([value, label]) => ({ value, label }));
  const assignmentOptions = Object.entries(ASSIGNMENT_LABEL).map(([value, label]) => ({ value, label }));
  const priorityOptions = plain(choices?.priorities ?? []);
  const locationOptions = options(choices?.locations ?? []);
  const moreCount = [
    query.repeat !== "all" && query.repeat,
    query.number,
    query.reportNo,
    query.actionType,
    query.source,
    query.companyId,
    query.checklistId,
    query.departmentId,
    query.assigneeId,
    query.createdFrom || query.createdTo,
    query.auditDateFrom || query.auditDateTo,
    query.closedFrom || query.closedTo,
    query.archived,
  ].filter(Boolean).length;

  const filterBar = (
    <FilterBar
      activeCount={active.length}
      onClear={clear}
      search={
        <SearchBox
          key={`search-${filterKey}`}
          label="Search action no., title, checklist, question, location or assignee"
          defaultValue={query.search}
          onSearch={(text) => set({ search: text.trim() })}
        />
      }
      chips={active.map((chip) => ({ key: chip.key, label: chip.label, onRemove: () => removeChip(chip.key) }))}
      resultCount={page?.total}
      resultLabel={(n) => `${n} ${n === 1 ? "action" : "actions"}`}
      more={
        <>
          <SelectField
            label="Repeat"
            value={query.repeat}
            options={Object.entries(REPEAT_LABEL).map(([value, label]) => ({ value, label }))}
            onChange={(e) => set({ repeat: e.target.value as ActionQuery["repeat"] })}
          />
          <TextField key={`number-${filterKey}`} label="Action no." defaultValue={query.number} onBlur={(e) => set({ number: e.target.value.trim() })} />
          <TextField key={`report-${filterKey}`} label="Report no." defaultValue={query.reportNo} onBlur={(e) => set({ reportNo: e.target.value.trim() })} />
          <SelectField
            label="Action type"
            placeholder="Any type"
            value={query.actionType}
            options={plain(choices?.actionTypes ?? [])}
            onChange={(e) => set({ actionType: e.target.value })}
          />
          <SelectField
            label="Source"
            placeholder="Any source"
            value={query.source}
            options={Object.entries(SOURCE_LABEL).map(([value, label]) => ({ value, label }))}
            onChange={(e) => set({ source: e.target.value as ActionQuery["source"] })}
          />
          <SelectField
            label="Company"
            placeholder="Any company"
            value={query.companyId}
            options={options(choices?.companies ?? [])}
            onChange={(e) => set({ companyId: e.target.value })}
          />
          <SelectField
            label="Checklist"
            placeholder="Any checklist"
            value={query.checklistId}
            options={options(choices?.checklists ?? [])}
            onChange={(e) => set({ checklistId: e.target.value })}
          />
          <SelectField
            label="Department"
            placeholder="Any department"
            value={query.departmentId}
            options={(choices?.departmentIds ?? []).map((id) => ({ value: id, label: departments.label(id) }))}
            onChange={(e) => set({ departmentId: e.target.value })}
          />
          <SelectField
            label="Assignee"
            placeholder="Anyone"
            value={query.assigneeId}
            options={options(choices?.assignees ?? [])}
            onChange={(e) => set({ assigneeId: e.target.value })}
          />
          <TextField label="Created from" type="date" value={query.createdFrom} onChange={(e) => set({ createdFrom: e.target.value })} />
          <TextField label="Created up to" type="date" value={query.createdTo} onChange={(e) => set({ createdTo: e.target.value })} />
          <TextField label="Audit date from" type="date" value={query.auditDateFrom} onChange={(e) => set({ auditDateFrom: e.target.value })} />
          <TextField label="Audit date up to" type="date" value={query.auditDateTo} onChange={(e) => set({ auditDateTo: e.target.value })} />
          <TextField label="Closed from" type="date" value={query.closedFrom} onChange={(e) => set({ closedFrom: e.target.value })} />
          <TextField label="Closed up to" type="date" value={query.closedTo} onChange={(e) => set({ closedTo: e.target.value })} />
          <Checkbox label="Archived actions" checked={query.archived} onChange={(e) => set({ archived: e.target.checked })} />
        </>
      }
      moreCount={moreCount}
    >
      <FilterButton label="Assignment" summary={query.assignment === "all" ? undefined : choiceLabel(assignmentOptions, query.assignment)}>
        <SelectField
          label="Assignment"
          value={query.assignment}
          options={assignmentOptions}
          onChange={(e) => set({ assignment: e.target.value as ActionQuery["assignment"] })}
        />
      </FilterButton>
      <FilterButton label="Status" summary={choiceLabel(statusOptions, query.status)}>
        <SelectField
          label="Status"
          placeholder="Any status"
          value={query.status}
          options={statusOptions}
          onChange={(e) => set({ status: e.target.value as ActionQuery["status"] })}
        />
      </FilterButton>
      <FilterButton label="Priority" summary={choiceLabel(priorityOptions, query.priority)}>
        <SelectField
          label="Priority"
          placeholder="Any priority"
          value={query.priority}
          options={priorityOptions}
          onChange={(e) => set({ priority: e.target.value })}
        />
      </FilterButton>
      <FilterButton label="Location" summary={choiceLabel(locationOptions, query.locationId)}>
        <SelectField
          label="Location"
          placeholder="Any location"
          value={query.locationId}
          options={locationOptions}
          onChange={(e) => set({ locationId: e.target.value })}
        />
      </FilterButton>
      <FilterButton label="Due" summary={rangeLabel(query.dueFrom, query.dueTo, formatDate)}>
        <TextField label="Due from" type="date" value={query.dueFrom} onChange={(e) => set({ dueFrom: e.target.value })} />
        <TextField label="Due up to" type="date" value={query.dueTo} onChange={(e) => set({ dueTo: e.target.value })} />
      </FilterButton>
      <ColumnChooser
        columns={columns.map((c) => ({ key: c.key, label: c.header, locked: c.locked }))}
        visible={visible}
        onChange={setVisible}
      />
      <Button variant="secondary" size="sm" disabled={exporting} onClick={() => void exportRows()}>
        {exporting ? "Exporting" : "Export"}
      </Button>
    </FilterBar>
  );

  return (
    <>
      <PageHeader title={query.archived ? "Archived actions" : "Manage actions"} actions={actions} />
      <SavedViews<ViewQuery> list="actions" current={viewQuery} onApply={applyView} />
      <div role="group" aria-label="Actions by status" className="ga-actions-overview">
        {OVERVIEW.map((o) => (
          <button
            key={o.key}
            type="button"
            className="ga-actions-overview__item"
            aria-pressed={query.status === o.status}
            onClick={() => set({ status: o.status })}
          >
            <span className="ga-actions-overview__count">{overview ? overview[o.key] : "-"}</span>
            <span>{o.label}</span>
          </button>
        ))}
      </div>
      {error ? (
        <ErrorPanel title="Could not load actions" message={error.message} code={error.code} onRetry={reload} />
      ) : (
        <DataTable
          caption={query.archived ? "Archived actions" : "Actions"}
          columns={columns.filter((c) => visible.includes(c.key))}
          rows={page?.items ?? []}
          getRowId={(a) => a.id}
          page={query.page}
          size={query.size}
          total={page?.total ?? 0}
          sort={{ key: SORT_COLUMN[query.sort], direction: query.direction }}
          sizeOptions={PAGE_SIZES}
          onChange={onTable}
          loading={loading}
          rowActions={
            query.archived && canRestore
              ? (a) => (
                  <Button
                    variant="secondary"
                    size="sm"
                    aria-label={`Restore ${a.number}`}
                    disabled={restoring === a.id}
                    onClick={() => void restore(a)}
                  >
                    Restore
                  </Button>
                )
              : undefined
          }
          emptyState={
            <EmptyState
              title={query.archived ? "No archived actions" : "No actions"}
              description="Nothing matches these filters. Change them or clear the filters."
            />
          }
          filters={filterBar}
        />
      )}
    </>
  );
}
