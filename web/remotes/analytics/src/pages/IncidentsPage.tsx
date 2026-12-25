import { useCan, useHost } from "@getaudits/host-contract";
import { Button, DataTable, EmptyState, ErrorPanel, Spinner, Status, Switch, type Column } from "@getaudits/ui-kit";
import { BarChart, type BarDatum } from "@getaudits/ui-parts/charts";
import { useSearchParams, Link } from "react-router";
import { analyticsFetch } from "../api/client";
import type { Count, IncidentRow, IncidentsOut } from "../api/generated/analytics/types.gen";
import { MultiPick } from "../filters/FilterPanel";
import { ANALYTICS } from "../features";
import { useFilters, useOptions } from "../filters/useFilters";
import { pageLink } from "../home/panels";
import { AnalyticsPage } from "../shared/AnalyticsPage";
import { day } from "../shared/format";
import { useChoiceParam, useListParam, useTableParams } from "../shared/pageParams";
import { Stat } from "../shared/Stat";
import { useResource } from "../shared/useResource";

export const INCIDENT_STATUSES = ["all", "submitted", "in_progress"] as const;
export const STATUS_LABELS: Record<string, string> = { all: "All", submitted: "Submitted", in_progress: "In progress" };
const DIMENSIONS = ["category", "severity", "classification"] as const;
type Dimension = (typeof DIMENSIONS)[number];
const SIZES = [25, 50, 100] as const;

/** The largest count with a name, for the headline figures. */
const most = (counts: Count[]) => counts.reduce<Count | null>((top, c) => (c.label && c.count > (top?.count ?? 0) ? c : top), null);
const incidents = (n: number) => `${n} ${n === 1 ? "incident" : "incidents"}`;

const bars = (counts: Count[]): BarDatum[] => counts.map((c) => ({ id: c.id ?? undefined, label: c.label ?? "Not set", value: c.count }));

/** Incident counts by category, severity, location and classification, and the list (FR-007-19). */
export function IncidentsPage({ root }: { root: string }) {
  const { apiClient } = useHost();
  const canExport = useCan(ANALYTICS.export);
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
    {
      key: "reportNo",
      header: "Incident",
      render: (r) => (
        <>
          <Link to={`/audits/${r.auditId}`}>{r.reportNo}</Link>
          <span className="ga-sub">{[day(r.auditDate), r.checklistName].filter(Boolean).join(", ")}</span>
        </>
      ),
    },
    { key: "locationName", header: "Location", render: (r) => r.locationName ?? "" },
    { key: "category", header: "Category", render: (r) => r.category ?? "Not set" },
    { key: "severity", header: "Severity", render: (r) => <Status>{r.severity ?? "Not set"}</Status> },
    { key: "classification", header: "Initial classification", render: (r) => r.classification ?? "Not set" },
    { key: "reporter", header: "Reported by", render: (r) => r.reporter ?? "" },
    { key: "status", header: "Status", render: (r) => <Status tone={r.status === "submitted" ? "ok" : "run"}>{STATUS_LABELS[r.status] ?? r.status}</Status> },
  ];
  const chosenText = DIMENSIONS.filter((x) => picked[x]).length;

  const clearPicks = () =>
    setParams((current) => {
      const out = new URLSearchParams(current);
      for (const key of [...DIMENSIONS, "page"]) out.delete(key);
      return out;
    });
  // Filters only: the other pages have settings of their own.
  const search = new URLSearchParams(query().replace(/^\?/, "")).toString();
  const category = d ? most(d.byCategory) : null;
  const location = d ? most(d.byLocation) : null;
  const nothing = d ? d.total === 0 && !chosenText && !d.byCategory.length && !d.byLocation.length : false;

  return (
    <AnalyticsPage
      title="Incidents"
      description="Reported on incident checklists, for the chosen filters."
      actions={
        <>
          <Link className="ga-button ga-button--secondary" to={pageLink(root, "incidents/summary", search)}>
            Incident summary
          </Link>
          {canExport ? (
            <Link className="ga-button ga-button--secondary" to={pageLink(root, "export", search, { type: "incidents" })}>
              Export
            </Link>
          ) : null}
        </>
      }
    >
      <div className="an-toolbar">
        <Switch label="Status" options={INCIDENT_STATUSES.map((s) => ({ value: s, label: STATUS_LABELS[s] ?? s }))} value={status} onChange={setStatus} />
        <MultiPick label="Reporter" choices={options.data?.auditors ?? []} chosen={reporters} onChange={setReporters} />
      </div>
      {result.status === "error" && !d ? (
        <ErrorPanel title="Incidents could not be loaded" message={result.message} onRetry={result.reload} />
      ) : !d ? (
        <Spinner label="Loading incidents" />
      ) : nothing ? (
        <EmptyState title="No incidents for these filters" description="Incidents come from submitted incident checklists. Try a longer period." />
      ) : (
        <>
          <div className="an-stats">
            <Stat label="Incidents" value={d.total} />
            {category ? <Stat label="Most common" value={category.label} change={incidents(category.count)} /> : null}
            {location ? <Stat label="Most affected location" value={location.label} change={incidents(location.count)} /> : null}
          </div>
          <div className="an-panels an-section">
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
          <div className="an-toolbar an-toolbar--split">
            <h2 className="an-heading">Incidents{chosenText ? " for the selected bars" : ""}</h2>
            {chosenText ? (
              <Button size="sm" onClick={clearPicks}>
                Show all incidents
              </Button>
            ) : (
              <p className="an-notice">Select a category, severity or classification to filter this list.</p>
            )}
          </div>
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
