import { useHost } from "@getaudits/host-contract";
import { EmptyState, ErrorPanel, Spinner } from "@getaudits/ui-kit";
import { analyticsFetch } from "../api/client";
import type { AuditorsOut } from "../api/generated/analytics/types.gen";
import { MultiPick } from "../filters/FilterPanel";
import { useFilters } from "../filters/useFilters";
import { AnalyticsPage } from "../shared/AnalyticsPage";
import { duration, num, pct } from "../shared/format";
import { useListParam } from "../shared/pageParams";
import { useResource } from "../shared/useResource";

/** Audits grouped by auditor, with an "Auditors" filter (FR-007-14). */
export function AuditorsPage({ root }: { root: string }) {
  const { apiClient } = useHost();
  const { query } = useFilters();
  const [chosen, setChosen] = useListParam("auditor");
  const base = query();
  // Every auditor for the filters, to offer in the Auditors list.
  const everyone = useResource((signal) => analyticsFetch<AuditorsOut>(apiClient, "/performance/auditors", { query: base, signal }), base);
  const params = new URLSearchParams(base.replace(/^\?/, ""));
  for (const id of chosen) params.append("auditor", id);
  const q = params.toString() ? `?${params.toString()}` : "";
  const result = useResource((signal) => analyticsFetch<AuditorsOut>(apiClient, "/performance/auditors", { query: q, signal }), `sel${q}`);
  const d = result.data;
  const choices = (everyone.data?.items ?? []).map((a) => ({ id: a.auditorId, name: a.auditorName ?? "Unnamed auditor" }));

  return (
    <AnalyticsPage root={root} title="Performance analysis" description="How each auditor's audits compare.">
      <div className="an-toolbar">
        <MultiPick label="Auditors" choices={choices} chosen={chosen} onChange={setChosen} />
      </div>
      {result.status === "error" && !d ? (
        <ErrorPanel title="Performance analysis could not be loaded" message={result.message} onRetry={result.reload} />
      ) : !d ? (
        <Spinner label="Loading performance analysis" />
      ) : d.items.length === 0 ? (
        <EmptyState title="No submitted audits for these filters" />
      ) : (
        <div className="an-table-wrap">
          <table className="ga-table" aria-busy={result.status === "loading" || undefined}>
            <caption className="ga-visually-hidden">Performance by auditor</caption>
            <thead>
              <tr>
                <th scope="col">Auditor</th>
                <th scope="col" className="an-num">Audits completed</th>
                <th scope="col" className="an-num">Average score</th>
                <th scope="col" className="an-num">Average failed answers per audit</th>
                <th scope="col" className="an-num">Average time, start to submit</th>
                <th scope="col" className="an-num">Submitted on the scheduled day</th>
              </tr>
            </thead>
            <tbody>
              {d.items.map((a) => (
                <tr key={a.auditorId}>
                  <th scope="row">{a.auditorName ?? "Unnamed auditor"}</th>
                  <td className="an-num">{a.completed}</td>
                  <td className="an-num">{num(a.averageScore)}</td>
                  <td className="an-num">{num(a.averageFailed)}</td>
                  <td className="an-num">{duration(a.averageDurationMinutes)}</td>
                  <td className="an-num">{pct(a.onScheduledDayShare)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </AnalyticsPage>
  );
}
