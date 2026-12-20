import { useHost } from "@getaudits/host-contract";
import { Button, EmptyState, ErrorPanel, SelectField, Spinner, useToast } from "@getaudits/ui-kit";
import { useState } from "react";
import { analyticsFetch } from "../api/client";
import { ApiFailure } from "../api/errors";
import type { SummaryFigures, SummaryOut } from "../api/generated/analytics/types.gen";
import { useFilters } from "../filters/useFilters";
import { AnalyticsPage } from "../shared/AnalyticsPage";
import { saveCsv } from "../shared/download";
import { num } from "../shared/format";
import { useChoiceParam } from "../shared/pageParams";
import { useResource } from "../shared/useResource";

const GROUPS = ["location", "company", "checklist"] as const;
const GROUP_LABELS: Record<(typeof GROUPS)[number], string> = { location: "Location", company: "Company", checklist: "Checklist" };

function Cells({ f, showInProgress }: { f: SummaryFigures; showInProgress: boolean }) {
  return (
    <>
      <td className="an-num">{f.completed}</td>
      {showInProgress ? <td className="an-num">{num(f.inProgress)}</td> : null}
      <td className="an-num">{num(f.averageScore)}</td>
      <td className="an-num">{num(f.lowestScore)}</td>
      <td className="an-num">{num(f.highestScore)}</td>
      <td className="an-num">{f.failedAnswers}</td>
      <td className="an-num">{f.above90}</td>
      <td className="an-num">{f.from70To89}</td>
      <td className="an-num">{f.below70}</td>
    </>
  );
}

/** Audits grouped by company, location or checklist, with a total row and CSV export (FR-007-11). */
export function SummaryPage({ root }: { root: string }) {
  const { apiClient } = useHost();
  const toast = useToast();
  const { query } = useFilters();
  const [groupBy, setGroupBy] = useChoiceParam("groupBy", GROUPS, "location");
  const [exporting, setExporting] = useState(false);
  const q = query({ groupBy });
  const result = useResource((signal) => analyticsFetch<SummaryOut>(apiClient, "/summary", { query: q, signal }), q);
  const d = result.data;
  const showInProgress = d ? d.total.inProgress !== null && d.total.inProgress !== undefined : false;

  async function exportCsv() {
    setExporting(true);
    try {
      await saveCsv(apiClient, "/summary/csv", q, `analytics-summary-${groupBy}.csv`);
      toast.show({ message: "Summary downloaded." });
    } catch (e) {
      toast.show({ tone: "error", message: e instanceof ApiFailure ? e.problem.message : "The summary could not be downloaded." });
    } finally {
      setExporting(false);
    }
  }

  return (
    <AnalyticsPage
      root={root}
      title="Summary"
      description="Audits completed and scores, grouped the way you choose."
      actions={
        <Button onClick={exportCsv} loading={exporting} disabled={!d || d.items.length === 0}>
          Export CSV
        </Button>
      }
    >
      <div className="an-toolbar">
        <SelectField
          label="Group by"
          value={groupBy}
          options={GROUPS.map((g) => ({ value: g, label: GROUP_LABELS[g] }))}
          onChange={(e) => setGroupBy(e.target.value as (typeof GROUPS)[number])}
        />
      </div>
      {result.status === "error" && !d ? (
        <ErrorPanel title="The summary could not be loaded" message={result.message} onRetry={result.reload} />
      ) : !d ? (
        <Spinner label="Loading the summary" />
      ) : d.items.length === 0 ? (
        <EmptyState title="No submitted audits for these filters" />
      ) : (
        <div className="an-table-wrap">
          <table className="ga-table" aria-busy={result.status === "loading" || undefined}>
            <caption className="ga-visually-hidden">Summary by {GROUP_LABELS[groupBy].toLowerCase()}</caption>
            <thead>
              <tr>
                <th scope="col">{GROUP_LABELS[groupBy]}</th>
                <th scope="col" className="an-num">Audits completed</th>
                {showInProgress ? <th scope="col" className="an-num">In progress</th> : null}
                <th scope="col" className="an-num">Average score</th>
                <th scope="col" className="an-num">Lowest score</th>
                <th scope="col" className="an-num">Highest score</th>
                <th scope="col" className="an-num">Failed answers</th>
                <th scope="col" className="an-num">90% and above</th>
                <th scope="col" className="an-num">70% to 89%</th>
                <th scope="col" className="an-num">Below 70%</th>
              </tr>
            </thead>
            <tbody>
              {d.items.map((r) => (
                <tr key={r.id}>
                  <th scope="row">{r.name ?? "Unnamed"}</th>
                  <Cells f={r} showInProgress={showInProgress} />
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="an-total">
                <th scope="row">Total</th>
                <Cells f={d.total} showInProgress={showInProgress} />
              </tr>
            </tfoot>
          </table>
        </div>
      )}
    </AnalyticsPage>
  );
}
