import { useHost } from "@getaudits/host-contract";
import {
  Button,
  DataTable,
  DateTimeText,
  EmptyState,
  ErrorPanel,
  FilterBar,
  FilterSelect,
  PageHeader,
  TextField,
  useToast,
  type Column,
} from "@getaudits/ui-kit";
import { useEffect, useState } from "react";
import { usePlatformClient } from "../api/client";
import { isAbort, problemOf, type ApiProblem } from "../api/errors";
import { VIEWER_ZONE } from "../users/ActivityDialog";
import {
  listTrail,
  saveTrailCsv,
  trailFacets,
  userOptions,
  words,
  type TrailEntry,
  type TrailFacets,
  type TrailFilters,
  type TrailPage,
} from "./governanceApi";

// 009 T17 (FR-009-21; AC-009-07, 11): every change across modules, newest first, with export.

const COLUMNS: Column<TrailEntry>[] = [
  {
    key: "at",
    header: "When",
    render: (e) => <DateTimeText value={e.at} timeZone={VIEWER_ZONE} />,
  },
  {
    key: "user",
    header: "Who",
    render: (e) => e.userName ?? (e.userId ? "Unknown user" : "System"),
  },
  { key: "module", header: "Module", render: (e) => words(e.module) },
  {
    key: "record",
    header: "Record",
    render: (e) => (
      <>
        {words(e.recordType)}
        {e.reference ? `: ${e.reference}` : ""}
      </>
    ),
  },
  { key: "action", header: "Action", render: (e) => words(e.action) },
  {
    key: "fields",
    header: "Fields changed",
    render: (e) => (e.summary.length ? e.summary.map(words).join(", ") : "None recorded"),
  },
];

const choices = (values: string[]) => values.map((v) => ({ value: v, label: words(v) }));

export function AuditTrailPage() {
  const client = usePlatformClient();
  const { apiClient } = useHost();
  const toast = useToast();
  const [filters, setFilters] = useState<TrailFilters>({});
  const [applied, setApplied] = useState<TrailFilters>({});
  const [paging, setPaging] = useState({ page: 1, size: 25 });
  const [data, setData] = useState<TrailPage | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [facets, setFacets] = useState<TrailFacets>({ modules: [], recordTypes: [], actions: [] });
  const [users, setUsers] = useState<{ value: string; label: string }[]>([]);
  const [exporting, setExporting] = useState(false);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    const abort = new AbortController();
    trailFacets(client, abort.signal).then(setFacets, () => undefined);
    userOptions(client, abort.signal).then(setUsers, () => undefined);
    return () => abort.abort();
  }, [client]);

  useEffect(() => {
    const abort = new AbortController();
    setLoading(true);
    setError(null);
    listTrail(client, applied, paging.page, paging.size, abort.signal).then(
      (page) => {
        setData(page);
        setLoading(false);
      },
      (err) => {
        if (isAbort(err)) return;
        setError(problemOf(err));
        setLoading(false);
      },
    );
    return () => abort.abort();
  }, [client, applied, paging, reload]);

  const set = (patch: Partial<TrailFilters>) => setFilters((f) => ({ ...f, ...patch }));
  const rangeBackwards = Boolean(
    filters.fromDay && filters.toDay && filters.toDay < filters.fromDay,
  );
  // Filters apply as they change; typing waits a moment so each key does not ask the server.
  useEffect(() => {
    if (rangeBackwards) return;
    const timer = setTimeout(() => {
      setApplied((prev) => (JSON.stringify(prev) === JSON.stringify(filters) ? prev : filters));
      setPaging((p) => (p.page === 1 ? p : { ...p, page: 1 }));
    }, 300);
    return () => clearTimeout(timer);
  }, [filters, rangeBackwards]);
  const activeCount = Object.values(filters).filter(
    (v) => typeof v === "string" && v.trim(),
  ).length;
  const exportCsv = async () => {
    setExporting(true);
    try {
      // The filters on screen, even inside the moment before they apply (CodeAnt on #417).
      await saveTrailCsv(apiClient, filters);
    } catch (err) {
      toast.show({ message: problemOf(err).message, tone: "error" });
    } finally {
      setExporting(false);
    }
  };

  return (
    <>
      <PageHeader
        title="Audit trail"
        description="Every change people make across GetAudits, newest first. Nothing here can be changed or removed."
        actions={
          <Button
            variant="secondary"
            loading={exporting}
            disabled={!data?.total || rangeBackwards}
            onClick={() => void exportCsv()}
          >
            Export CSV
          </Button>
        }
      />
      {error ? (
        <ErrorPanel
          title="The audit trail could not be loaded"
          message={error.message}
          code={error.code}
          onRetry={() => setReload((n) => n + 1)}
        />
      ) : (
        <DataTable
          caption="Audit trail"
          columns={COLUMNS}
          rows={data?.items ?? []}
          getRowId={(e) => `${e.module}-${e.id}`}
          page={paging.page}
          size={paging.size}
          total={data?.total ?? 0}
          loading={loading}
          onChange={(q) => setPaging({ page: q.page, size: q.size })}
          emptyState={
            <EmptyState
              title="No changes match these filters"
              description="Clear the filters or widen the dates."
            />
          }
          filters={
            <FilterBar
              label="Audit trail filters"
              activeCount={activeCount}
              onClear={() => setFilters({})}
            >
              <FilterSelect
                label="Who"
                placeholder="Anyone"
                value={filters.userId ?? ""}
                options={users}
                onChange={(e) => set({ userId: e.target.value || undefined })}
              />
              <FilterSelect
                label="Module"
                placeholder="Any module"
                value={filters.module ?? ""}
                options={choices(facets.modules)}
                onChange={(e) => set({ module: e.target.value || undefined })}
              />
              <FilterSelect
                label="Record type"
                placeholder="Any record"
                value={filters.recordType ?? ""}
                options={choices(facets.recordTypes)}
                onChange={(e) => set({ recordType: e.target.value || undefined })}
              />
              <FilterSelect
                label="Action"
                placeholder="Any action"
                value={filters.action ?? ""}
                options={choices(facets.actions)}
                onChange={(e) => set({ action: e.target.value || undefined })}
              />
              <TextField
                label="Record"
                hint="Part of a name, code or report number"
                value={filters.reference ?? ""}
                maxLength={100}
                onChange={(e) => set({ reference: e.target.value })}
              />
              <TextField
                label="From"
                type="date"
                value={filters.fromDay ?? ""}
                onChange={(e) => set({ fromDay: e.target.value || undefined })}
              />
              <TextField
                label="To"
                type="date"
                value={filters.toDay ?? ""}
                error={rangeBackwards ? "The end date is before the start date." : undefined}
                onChange={(e) => set({ toDay: e.target.value || undefined })}
              />
            </FilterBar>
          }
        />
      )}
    </>
  );
}
