import { useHost } from "@getaudits/host-contract";
import { EmptyState, ErrorPanel, SelectField, Spinner } from "@getaudits/ui-kit";
import { analyticsFetch } from "../api/client";
import type { PerformanceOut, PerformanceRow } from "../api/generated/analytics/types.gen";
import { useFilters } from "../filters/useFilters";
import { AnalyticsPage } from "../shared/AnalyticsPage";
import { day, num } from "../shared/format";
import { useChoiceParam } from "../shared/pageParams";
import { useResource } from "../shared/useResource";

const GROUPS = ["location", "checklist", "company"] as const;
const GROUP_LABELS: Record<(typeof GROUPS)[number], string> = { location: "Location", checklist: "Checklist", company: "Company" };

const signed = (v: number | null | undefined) => (v === null || v === undefined ? "No earlier data" : `${v > 0 ? "+" : ""}${v}`);

/** The score trend in words and an arrow; the words carry the meaning, not the colour. */
function Direction({ row }: { row: PerformanceRow }) {
  if (row.direction === "up") return <span className="an-up"><span aria-hidden="true">▲ </span>Rising</span>;
  if (row.direction === "down") return <span className="an-down"><span aria-hidden="true">▼ </span>Falling</span>;
  if (row.direction === "same") return <span>No change</span>;
  return <span className="an-notice">No earlier data</span>;
}

/** The chosen period against the previous one of the same length (FR-007-13). */
export function PerformancePage({ root }: { root: string }) {
  const { apiClient } = useHost();
  const { query } = useFilters();
  const [groupBy, setGroupBy] = useChoiceParam("groupBy", GROUPS, "location");
  const q = query({ groupBy });
  const result = useResource((signal) => analyticsFetch<PerformanceOut>(apiClient, "/performance", { query: q, signal }), q);
  const d = result.data;
  const periodText = d
    ? `${day(d.period.dateFrom)} to ${day(d.period.dateTo)}, against ${day(d.previousPeriod.dateFrom)} to ${day(d.previousPeriod.dateTo)}`
    : undefined;

  return (
    <AnalyticsPage root={root} title="Performance" description={periodText ?? "This period against the previous one."}>
      <div className="an-toolbar">
        <SelectField
          label="Compare by"
          value={groupBy}
          options={GROUPS.map((g) => ({ value: g, label: GROUP_LABELS[g] }))}
          onChange={(e) => setGroupBy(e.target.value as (typeof GROUPS)[number])}
        />
      </div>
      {result.status === "error" && !d ? (
        <ErrorPanel title="Performance could not be loaded" message={result.message} onRetry={result.reload} />
      ) : !d ? (
        <Spinner label="Loading performance" />
      ) : d.items.length === 0 ? (
        <EmptyState title="No submitted audits in either period" />
      ) : (
        <div className="an-table-wrap">
          <table className="ga-table" aria-busy={result.status === "loading" || undefined}>
            <caption className="ga-visually-hidden">Performance by {GROUP_LABELS[groupBy].toLowerCase()}</caption>
            <thead>
              <tr>
                <th scope="col">{GROUP_LABELS[groupBy]}</th>
                <th scope="col" className="an-num">Audits</th>
                <th scope="col" className="an-num">Audits, previous</th>
                <th scope="col" className="an-num">Change</th>
                <th scope="col" className="an-num">Average score</th>
                <th scope="col" className="an-num">Average, previous</th>
                <th scope="col" className="an-num">Change</th>
                <th scope="col" className="an-num">Failed answers</th>
                <th scope="col" className="an-num">Failed, previous</th>
                <th scope="col" className="an-num">Change</th>
                <th scope="col">Score trend</th>
              </tr>
            </thead>
            <tbody>
              {d.items.map((r) => (
                <tr key={r.id}>
                  <th scope="row">{r.name ?? "Unnamed"}</th>
                  <td className="an-num">{r.current.completed}</td>
                  <td className="an-num">{r.previous.completed}</td>
                  <td className="an-num">{signed(r.completedChange)}</td>
                  <td className="an-num">{num(r.current.averageScore)}</td>
                  <td className="an-num">{num(r.previous.averageScore)}</td>
                  <td className="an-num">{signed(r.averageChange)}</td>
                  <td className="an-num">{r.current.failedAnswers}</td>
                  <td className="an-num">{r.previous.failedAnswers}</td>
                  <td className="an-num">{signed(r.failedChange)}</td>
                  <td><Direction row={r} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </AnalyticsPage>
  );
}
