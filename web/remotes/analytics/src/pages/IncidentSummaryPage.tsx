import { useHost } from "@getaudits/host-contract";
import { Button, EmptyState, ErrorPanel, SelectField, Spinner } from "@getaudits/ui-kit";
import { useSearchParams } from "react-router";
import { analyticsFetch } from "../api/client";
import type { Count, IncidentSummaryOut } from "../api/generated/analytics/types.gen";
import { MultiPick } from "../filters/FilterPanel";
import { useFilters, useOptions } from "../filters/useFilters";
import { AnalyticsPage } from "../shared/AnalyticsPage";
import { useChoiceParam, useListParam } from "../shared/pageParams";
import { useResource } from "../shared/useResource";
import { INCIDENT_STATUSES, STATUS_LABELS } from "./IncidentsPage";

const GROUPS = ["company", "locationTag"] as const;
const GROUP_LABELS: Record<(typeof GROUPS)[number], string> = { company: "Company", locationTag: "Location tag" };

const listOf = (counts: Count[]) => (counts.length ? counts.map((c) => `${c.label ?? "Not set"}: ${c.count}`).join(", ") : "None");

/** Incident counts grouped by company or location tag, with Reset (FR-007-20). */
export function IncidentSummaryPage({ root }: { root: string }) {
  const { apiClient } = useHost();
  const { query } = useFilters();
  const options = useOptions();
  const [, setParams] = useSearchParams();
  const [groupBy, setGroupBy] = useChoiceParam("groupBy", GROUPS, "company");
  const [status, setStatus] = useChoiceParam("status", INCIDENT_STATUSES, "all");
  const [reporters, setReporters] = useListParam("reporter");
  const extra = new URLSearchParams(query({ groupBy, status }).replace(/^\?/, ""));
  for (const r of reporters) extra.append("reporter", r);
  const q = `?${extra.toString()}`;
  const result = useResource((signal) => analyticsFetch<IncidentSummaryOut>(apiClient, "/incidents/summary", { query: q, signal }), q);
  const d = result.data;
  // Head the rows with the grouping they were counted by, so rows still shown while a new
  // grouping loads are never labelled wrongly (CodeAnt review, PR #368).
  const shownGroup: (typeof GROUPS)[number] = d?.groupBy === "locationTag" ? "locationTag" : "company";
  const resetPage = () =>
    setParams((current) => {
      const out = new URLSearchParams(current);
      for (const key of ["groupBy", "status", "reporter"]) out.delete(key);
      return out;
    });

  return (
    <AnalyticsPage root={root} title="Incident summary" description="Incident counts by company or location tag.">
      <div className="an-toolbar">
        <SelectField
          label="Group by"
          value={groupBy}
          options={GROUPS.map((g) => ({ value: g, label: GROUP_LABELS[g] }))}
          onChange={(e) => setGroupBy(e.target.value as (typeof GROUPS)[number])}
        />
        <SelectField
          label="Status"
          value={status}
          options={INCIDENT_STATUSES.map((s) => ({ value: s, label: STATUS_LABELS[s] ?? s }))}
          onChange={(e) => setStatus(e.target.value as (typeof INCIDENT_STATUSES)[number])}
        />
        <MultiPick label="Reporter" choices={options.data?.auditors ?? []} chosen={reporters} onChange={setReporters} />
        <Button variant="ghost" onClick={resetPage}>
          Reset summary
        </Button>
      </div>
      {result.status === "error" && !d ? (
        <ErrorPanel title="The incident summary could not be loaded" message={result.message} onRetry={result.reload} />
      ) : !d ? (
        <Spinner label="Loading the incident summary" />
      ) : d.items.length === 0 ? (
        <EmptyState title="No incidents for these filters" />
      ) : (
        <div className="an-table-wrap">
          <table className="ga-table" aria-busy={result.status === "loading" || undefined}>
            <caption className="ga-visually-hidden">Incidents by {GROUP_LABELS[shownGroup].toLowerCase()}</caption>
            <thead>
              <tr>
                <th scope="col">{GROUP_LABELS[shownGroup]}</th>
                <th scope="col" className="an-num">Incidents</th>
                <th scope="col">By category</th>
                <th scope="col">By severity</th>
              </tr>
            </thead>
            <tbody>
              {d.items.map((g) => (
                <tr key={g.id ?? "none"}>
                  <th scope="row">{g.name ?? (shownGroup === "locationTag" ? "No tag" : "Unnamed")}</th>
                  <td className="an-num">{g.total}</td>
                  <td>{listOf(g.byCategory)}</td>
                  <td>{listOf(g.bySeverity)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </AnalyticsPage>
  );
}
