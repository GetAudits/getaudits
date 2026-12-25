import { useCan } from "@getaudits/host-contract";
import { Button, Checkbox, DataTable, EmptyState, ErrorPanel, FilterBar, FilterSelect, FilterButton, choiceLabel, formatDate, formatInZone, Score, PageHeader, rangeLabel, SearchBox, SelectField, TextField, useToast, type Column, type TableQuery } from "@getaudits/ui-kit";
import { ColumnChooser } from "@getaudits/ui-parts/columns";
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { Link } from "react-router";
import { useAuditsClient } from "../api/client";
import { isAbort, problemOf, unwrap } from "../api/errors";
import { restoreApiAuditsAuditsAuditIdRestorePost } from "../api/generated/audits/sdk.gen";
import { ACTIONS } from "../features";
import { APPROVAL_LABEL } from "../shared/approval";
import { useDepartments } from "../shared/useDepartments";
import { usePagedList } from "../shared/usePagedList";
import {
  chips,
  exportCsv,
  initialQuery,
  isoDate,
  last30Days,
  listAudits,
  loadFilterOptions,
  PAGE_SIZES,
  RATING_LABEL,
  saveFile,
  STATUS_LABEL,
  todayRange,
  viewFilters,
  type AuditPage,
  type AuditQuery,
  type AuditRow,
  type ChipKey,
  type FilterOptionsOut,
  type SortKey,
  type ViewQuery,
} from "./auditsApi";
import { SavedViews } from "./SavedViews";

type Col = Column<AuditRow> & { locked?: boolean };

const SORTABLE: Record<string, SortKey> = {
  reportNo: "reportNo",
  company: "companyName",
  checklist: "checklistName",
  version: "versionNumber",
  location: "locationName",
  date: "auditDate",
  updated: "updatedAt",
  auditor: "auditorName",
  status: "status",
  score: "score",
};
const SORT_COLUMN = Object.fromEntries(Object.entries(SORTABLE).map(([col, key]) => [key, col])) as Record<
  SortKey,
  string
>;

/** Columns a person can add with the column chooser; the list opens without them (023). */
const EXTRA_COLUMNS = new Set(["company", "version", "department", "updated"]);

/** A calendar date in the tenant's format (009 T17; FR-009-20). */
const dateText = (iso: string): string => formatDate(iso);

const options = (items: { id: string; name: string }[]) => items.map((i) => ({ value: i.id, label: i.name }));

export type AuditsPageProps = {
  /** The module root, for example "/audits/", for links to one audit. */
  root: string;
  /** Header actions (Start audit), given by the App. */
  actions?: ReactNode;
};

/** The audits list with filters, chips, columns, sorting, paging and archived (FR-005-22 to 26). */
export function AuditsPage({ root, actions }: AuditsPageProps) {
  const client = useAuditsClient();
  const toast = useToast();
  const canRestore = useCan(ACTIONS.archive);
  const canStart = useCan(ACTIONS.create);
  const departments = useDepartments();
  const initial = useMemo(() => initialQuery(), []);
  const load = useCallback((q: AuditQuery, signal: AbortSignal) => listAudits(client, q, signal), [client]);
  const { query, data, loading, error, reload, filter, setPage, reset } = usePagedList<AuditRow, AuditQuery>(
    initial,
    load as (q: AuditQuery, s: AbortSignal) => Promise<AuditPage>,
  );
  const page = data as AuditPage | null;
  const [choices, setChoices] = useState<FilterOptionsOut | null>(null);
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

  const names = useMemo(() => {
    const lookup = (items: { id: string; name: string }[] | undefined, fallback: string) => {
      const map = new Map((items ?? []).map((i) => [i.id, i.name]));
      return (id: string) => map.get(id) ?? fallback;
    };
    return {
      company: lookup(choices?.companies, "Unknown company"),
      checklist: lookup(choices?.checklists, "Unknown checklist"),
      location: lookup(choices?.locations, "Unknown location"),
      auditor: lookup(choices?.auditors, "Unknown person"),
      department: departments.label,
    };
  }, [choices, departments.label]);

  const columns: Col[] = useMemo(
    () => [
      {
        key: "reportNo",
        header: "Report no.",
        sortable: true,
        locked: true,
        nowrap: true,
        render: (a) => <Link to={`${root}${a.id}`}>{a.reportNo}</Link>,
      },
      { key: "company", header: "Company", sortable: true, render: (a) => a.companyName },
      {
        key: "checklist",
        header: "Checklist",
        sortable: true,
        locked: true,
        // FR-009-28: an audit started with a group links to the group's other audits.
        render: (a) =>
          a.groupRef ? (
            <>
              {a.checklistName}{" "}
              <Link to={`${root}groups/${a.groupRef}`}>Group: {a.groupName ?? "open"}</Link>
            </>
          ) : (
            a.checklistName
          ),
      },
      { key: "version", header: "Version", sortable: true, render: (a) => `Version ${a.versionNumber}` },
      {
        key: "department",
        header: "Department",
        render: (a) => (a.departmentIds.length ? a.departmentIds.map((id) => departments.label(id)).join(", ") : "None"),
      },
      { key: "location", header: "Location", sortable: true, render: (a) => a.locationName },
      { key: "date", header: "Date", nowrap: true, sortable: true, render: (a) => dateText(a.auditDate) },
      {
        key: "updated",
        header: "Last updated",
        sortable: true,
        render: (a) => {
          const t = formatInZone(a.updatedAt, a.timeZone);
          return t ? <time dateTime={t.iso}>{`${t.text} ${t.zoneName}`}</time> : a.updatedAt;
        },
      },
      { key: "auditor", header: "Auditor", sortable: true, render: (a) => a.auditorName },
      {
        key: "status",
        header: "Status",
        sortable: true,
        // FR-009-04: a submitted audit held for approval says so.
        render: (a) => (a.approvalStatus === "pending" ? `${STATUS_LABEL[a.status]}, ${APPROVAL_LABEL.pending.toLowerCase()}` : STATUS_LABEL[a.status]),
      },
      { key: "score", header: "Score", sortable: true, render: (a) => (
          <Score
            size="sm"
            value={a.percentage}
            marks={a.marks}
            emptyText="No score"
            detail={a.percentage === null || a.percentage === undefined ? undefined : `${a.score} of ${a.maxScore}`}
          />
        ),
      },
      {
        key: "rating",
        header: "Rating",
        render: (a) => <span className={`ga-audits-rating ga-audits-rating--${a.rating}`}>{RATING_LABEL[a.rating]}</span>,
      },
    ],
    [departments, root],
  );
  const [visible, setVisible] = useState(() => columns.filter((c) => !EXTRA_COLUMNS.has(c.key)).map((c) => c.key));

  const set = (patch: Partial<AuditQuery>) => filter(patch);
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
    set({ [key]: "" } as Partial<AuditQuery>);
    if (key === "search") setFilterKey((k) => k + 1);
  };
  const restore = async (row: AuditRow) => {
    setRestoring(row.id);
    try {
      await unwrap(restoreApiAuditsAuditsAuditIdRestorePost({ client, path: { audit_id: row.id } }));
      toast.show({ tone: "success", message: `${row.reportNo} restored` });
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
      const text = await exportCsv(client, query, visible);
      saveFile(`audits-${isoDate(new Date())}.csv`, text);
    } catch (err) {
      const problem = problemOf(err);
      const message =
        problem.code === "too_many_rows" ? "Too many audits to export at once. Narrow the filters and try again." : problem.message;
      toast.show({ tone: "error", message });
    } finally {
      setExporting(false);
    }
  };

  // A saved view keeps the filters, sort and visible columns (FR-006-29).
  const viewQuery: ViewQuery = { ...viewFilters(query), columns: visible };
  const applyView = (saved: Partial<ViewQuery>) => {
    const { columns: shown, ...rest } = saved;
    filter({ ...initial, ...rest } as Partial<AuditQuery>);
    if (Array.isArray(shown)) {
      setVisible(columns.filter((c) => c.locked || shown.includes(c.key)).map((c) => c.key));
    }
    setFilterKey((k) => k + 1);
  };

  const active = chips(query, names);
  const checklist = choices?.checklists.find((c) => c.id === query.checklistId);

  const companyOptions = options(choices?.companies ?? []);
  const checklistOptions = options(choices?.checklists ?? []);
  const locationOptions = options(choices?.locations ?? []);
  const checklistName = choiceLabel(checklistOptions, query.checklistId);
  const statusOptions = Object.entries(STATUS_LABEL).map(([value, label]) => ({ value, label }));
  const moreCount = [
    query.departmentId,
    query.auditorId,
    query.scoreMin || query.scoreMax,
    query.updatedFrom || query.updatedTo,
    query.archived,
  ].filter(Boolean).length;

  const filterBar = (
    <FilterBar
      activeCount={active.length}
      onClear={clear}
      search={
        <SearchBox
          key={`search-${filterKey}`}
          label="Search report no., company, checklist, location or auditor"
          onSearch={(text) => set({ search: text.trim() })}
        />
      }
      chips={active.map((chip) => ({ key: chip.key, label: chip.label, onRemove: () => removeChip(chip.key) }))}
      resultCount={page?.total}
      resultLabel={(n) => `${n} ${n === 1 ? "audit" : "audits"}`}
      more={
        <>
          <SelectField
            label="Department"
            placeholder="Any department"
            value={query.departmentId}
            options={(choices?.departmentIds ?? []).map((id) => ({ value: id, label: departments.label(id) }))}
            onChange={(e) => set({ departmentId: e.target.value })}
          />
          <SelectField
            label="Auditor"
            placeholder="Anyone"
            value={query.auditorId}
            options={options(choices?.auditors ?? [])}
            onChange={(e) => set({ auditorId: e.target.value })}
          />
          <TextField
            label="Score from (%)"
            type="number"
            min={0}
            max={100}
            value={query.scoreMin}
            onChange={(e) => set({ scoreMin: e.target.value })}
          />
          <TextField
            label="Score up to (%)"
            type="number"
            min={0}
            max={100}
            value={query.scoreMax}
            onChange={(e) => set({ scoreMax: e.target.value })}
          />
          <TextField label="Updated from" type="date" value={query.updatedFrom} onChange={(e) => set({ updatedFrom: e.target.value })} />
          <TextField label="Updated up to" type="date" value={query.updatedTo} onChange={(e) => set({ updatedTo: e.target.value })} />
          <Checkbox label="Archived" checked={query.archived} onChange={(e) => set({ archived: e.target.checked })} />
        </>
      }
      moreCount={moreCount}
    >
      <FilterButton label="Dates" summary={rangeLabel(query.dateFrom, query.dateTo, dateText)}>
        <TextField label="Date from" type="date" value={query.dateFrom} onChange={(e) => set({ dateFrom: e.target.value })} />
        <TextField label="Date to" type="date" value={query.dateTo} onChange={(e) => set({ dateTo: e.target.value })} />
        <div className="ga-audits-quick-dates">
          <Button variant="secondary" size="sm" onClick={() => set(todayRange())}>
            Today
          </Button>
          <Button variant="secondary" size="sm" onClick={() => set(last30Days())}>
            Last 30 days
          </Button>
        </div>
      </FilterButton>
      <FilterSelect
        label="Company"
        placeholder="Any company"
        value={query.companyId}
        options={companyOptions}
        onChange={(e) => set({ companyId: e.target.value })}
      />
      <FilterButton label="Checklist" summary={checklistName && (query.versionNumber ? `${checklistName}, version ${query.versionNumber}` : checklistName)}>
        <SelectField
          label="Checklist"
          placeholder="Any checklist"
          value={query.checklistId}
          options={checklistOptions}
          onChange={(e) => set({ checklistId: e.target.value, versionNumber: "" })}
        />
        <SelectField
          label="Version"
          placeholder="Any version"
          value={query.versionNumber}
          disabled={!checklist}
          options={(checklist?.versions ?? []).map((v) => ({ value: String(v), label: `Version ${v}` }))}
          onChange={(e) => set({ versionNumber: e.target.value })}
        />
      </FilterButton>
      <FilterSelect
        label="Location"
        placeholder="Any location"
        value={query.locationId}
        options={locationOptions}
        onChange={(e) => set({ locationId: e.target.value })}
      />
      <FilterSelect
        label="Status"
        placeholder="Any status"
        value={query.status}
        options={statusOptions}
        onChange={(e) => set({ status: e.target.value as AuditQuery["status"] })}
      />
      <ColumnChooser
        columns={columns.map((c) => ({ key: c.key, label: c.header, locked: c.locked }))}
        visible={visible}
        onChange={setVisible}
      />
      <Button variant="secondary" disabled={exporting} onClick={() => void exportRows()}>
        {exporting ? "Exporting" : "Export"}
      </Button>
    </FilterBar>
  );

  return (
    <>
      <PageHeader title={query.archived ? "Archived audits" : "Audits"} actions={actions} />
      <SavedViews<ViewQuery> list="audits" current={viewQuery} onApply={applyView} />
      {error ? (
        <ErrorPanel title="Could not load audits" message={error.message} code={error.code} onRetry={reload} />
      ) : (
        <DataTable
          caption={query.archived ? "Archived audits" : "Audits"}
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
                    aria-label={`Restore ${a.reportNo}`}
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
              title={query.archived ? "No archived audits" : "No audits"}
              description="Nothing matches these dates and filters. Change the dates or clear the filters."
              action={!query.archived && canStart ? <Link className="ga-button ga-button--secondary" to={`${root}start`}>Start an audit</Link> : undefined}
            />
          }
          filters={filterBar}
        />
      )}
    </>
  );
}
