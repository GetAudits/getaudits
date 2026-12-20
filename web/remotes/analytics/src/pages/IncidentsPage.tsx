import { useHost } from "@getaudits/host-contract";
import { BarChart, DataTable, EmptyState, ErrorPanel, SelectField, Spinner, type BarDatum, type Column } from "@getaudits/ui-kit";
import { useSearchParams, Link } from "react-router";
import { analyticsFetch } from "../api/client";
import type { Count, IncidentRow, IncidentsOut } from "../api/generated/analytics/types.gen";
import { MultiPick } from "../filters/FilterPanel";
import { useFilters, useOptions } from "../filters/useFilters";
import { AnalyticsPage } from "../shared/AnalyticsPage";
import { day } from "../shared/format";
import { useChoiceParam, useListParam, useTableParams } from "../shared/pageParams";
import { useResource } from "../shared/useResource";

export const INCIDENT_STATUSES = ["all", "submitted", "in_progress"] as const;
export const STATUS_LABELS: Record<string, string> = { all: "All", submitted: "Submitted", in_progress: "In progress" };
const DIMENSIONS = ["category", "severity", "classification"] as const;
type Dimension = (typeof DIMENSIONS)[number];
const SIZES = [25, 50, 100] as const;

const bars = (counts: Count[]): BarDatum[] => counts.map((c) => ({ id: c.id ?? undefined, label: c.label ?? "Not set", value: c.count }));

/** Incident counts by category, severity, location and classification, and the list (FR-007-19). */
export function IncidentsPage({ root }: { root: string }) {
  const { apiClient } = useHost();
  const { query } = useFilters();
  const options = useOptions();
  const [params, setParams] = useSearchParams();
  const [status, setStatus] = useChoiceParam("status", INCIDENT_STATUSES, "all");
  const [reporters, setReporters] = useListParam("reporter");
  const [table, setTable] = useTableParams([], SIZES);
  const picked: Record<Dimension, string> = {
    category: params.get("category") ?? "",
    severity: params.get("severity") ?? "",
    classification: params.get("classification") ?? "",
  };
  const pick = (dimension: Dimension, id: string | undefined) =>
    setParams((current) => {
      const out = new URLSearchParams(current);
      if (!id || out.get(dimension) === id) out.delete(dimension);
      else out.set(dimension, id);
      out.delete("page");
      return out;
    });

  const extra = new URLSearchParams(query({ status, page: String(table.page), size: String(table.size) }).replace(/^\?/, ""));
  for (const r of reporters) extra.append("reporter", r);
  for (const d of DIMENSIONS) if (picked[d]) extra.set(d, picked[d]);
  const q = `?${extra.toString()}`;
  const result = useResource((signal) => analyticsFetch<IncidentsOut>(apiClient, "/incidents", { query: q, signal }), q);
  const d = result.data;

  const columns: Column<IncidentRow>[] = [
    { key: "reportNo", header: "Report", render: (r) => <Link to={`/audits/${r.auditId}`}>{r.reportNo}</Link> },
    { key: "auditDate", header: "Date", render: (r) => day(r.auditDate) },
    { key: "locationName", header: "Location", render: (r) => r.locationName ?? "" },
    { key: "category", header: "Category", render: (r) => r.category ?? "Not set" },
    { key: "severity", header: "Severity", render: (r) => r.severity ?? "Not set" },
    { key: "classification", header: "Initial classification", render: (r) => r.classification ?? "Not set" },
    { key: "reporter", header: "Reporter", render: (r) => r.reporter ?? "" },
    { key: "status", header: "Status", render: (r) => STATUS_LABELS[r.status] ?? r.status },
  ];
  const chosenText = DIMENSIONS.filter((x) => picked[x]).length;

  return (
    <AnalyticsPage root={root} title="Incident dashboard" description="Incidents reported on incident forms for the chosen filters.">
      <div className="an-toolbar">
        <SelectField
          label="Status"
          value={status}
          options={INCIDENT_STATUSES.map((s) => ({ value: s, label: STATUS_LABELS[s] ?? s }))}
          onChange={(e) => setStatus(e.target.value as (typeof INCIDENT_STATUSES)[number])}
        />
        <MultiPick label="Reporter" choices={options.data?.auditors ?? []} chosen={reporters} onChange={setReporters} />
      </div>
      {result.status === "error" && !d ? (
        <ErrorPanel title="Incidents could not be loaded" message={result.message} onRetry={result.reload} />
      ) : !d ? (
        <Spinner label="Loading incidents" />
      ) : (
        <>
          <p className="an-notice">Select a category, severity or classification bar to filter the list; select it again to clear.</p>
          <div className="an-charts">
            <BarChart title="By category" labelHeader="Category" valueLabel="Incidents" data={bars(d.byCategory)} onSelect={(b) => pick("category", b.id)} selectedId={picked.category || undefined} />
            <BarChart title="By severity" labelHeader="Severity" valueLabel="Incidents" data={bars(d.bySeverity)} onSelect={(b) => pick("severity", b.id)} selectedId={picked.severity || undefined} />
            <BarChart
              title="By initial classification"
              labelHeader="Classification"
              valueLabel="Incidents"
              data={bars(d.byClassification)}
              onSelect={(b) => pick("classification", b.id)}
              selectedId={picked.classification || undefined}
            />
            <BarChart title="By location" labelHeader="Location" valueLabel="Incidents" data={bars(d.byLocation)} />
          </div>
          <h2>Incidents{chosenText ? " for the selected bars" : ""}</h2>
          <DataTable
            caption="Incidents"
            columns={columns}
            rows={d.items}
            getRowId={(r) => r.auditId}
            page={d.page}
            size={d.size}
            total={d.total}
            sizeOptions={[...SIZES]}
            onChange={(next) => setTable({ page: next.page, size: next.size, sort: null })}
            loading={result.status === "loading"}
            emptyState={<EmptyState title="No incidents for these filters" />}
          />
        </>
      )}
    </AnalyticsPage>
  );
}
