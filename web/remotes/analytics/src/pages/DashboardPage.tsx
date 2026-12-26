import { useCan, useHost } from "@getaudits/host-contract";
import { DataTable, EmptyState, ErrorPanel, type Column } from "@getaudits/ui-kit";
import { Stat } from "../shared/Stat";
import { Link } from "react-router";
import { analyticsFetch } from "../api/client";
import type { PageQuestionRow, QuestionRow, SummaryOut } from "../api/generated/analytics/types.gen";
import { ANALYTICS } from "../features";
import { useFilters } from "../filters/useFilters";
import { pageLink } from "../home/panels";
import { AnalyticsPage } from "../shared/AnalyticsPage";
import { pct } from "../shared/format";
import { Meter } from "../shared/Meter";
import { TABLE_SIZES, useTableParams } from "../shared/pageParams";
import { useResource } from "../shared/useResource";

const SORT_KEYS = ["questionText", "sectionTitle", "checklistName", "answered", "failed", "failureRate", "averageScore", "comments"] as const;

/**
 * The figures strip above the questions (018 FR-018-10): the Summary page's totals for the same
 * filters, so the two pages always agree. In progress shows only where the tenant counts it.
 */
function DashboardFigures() {
  const { apiClient } = useHost();
  const { query } = useFilters();
  const q = query({ groupBy: "location" });
  const result = useResource((signal) => analyticsFetch<SummaryOut>(apiClient, "/summary", { query: q, signal }), q);
  const t = result.data?.total;
  if (!t) return null;
  return (
    <div className="an-stats">
      <Stat label="Failed answers" value={t.failedAnswers} change={`Across ${t.completed} ${t.completed === 1 ? "audit" : "audits"}`} />
      <Stat label="Average score" value={pct(t.averageScore)} />
      <Stat label="Audits completed" value={t.completed} />
      {t.inProgress === null || t.inProgress === undefined ? null : <Stat label="In progress" value={t.inProgress} />}
    </div>
  );
}

/** Questions for the filter, sorted by failure rate by default, paged on the server (FR-007-09). */
export function DashboardPage({ root }: { root: string }) {
  const { apiClient } = useHost();
  const canExport = useCan(ANALYTICS.export);
  const { query, search } = useFilters();
  const [table, setTable] = useTableParams(SORT_KEYS);
  const q = query({
    page: String(table.page),
    size: String(table.size),
    sort: table.sort?.key,
    order: table.sort?.direction,
  });
  const result = useResource((signal) => analyticsFetch<PageQuestionRow>(apiClient, "/dashboard/questions", { query: q, signal }), q);
  const detailSearch = (() => {
    const params = new URLSearchParams(search);
    for (const key of ["page", "size", "sort", "order"]) params.delete(key);
    return params.toString();
  })();

  const columns: Column<QuestionRow>[] = [
    {
      key: "questionText",
      header: "Question",
      sortable: true,
      render: (r) => (
        <>
        <Link to={pageLink(root, `dashboard/${r.checklistId}/${encodeURIComponent(r.questionId)}`, detailSearch)}>
          {r.questionText ?? "Untitled question"}
        </Link>
          <span className="ga-sub">{[r.checklistName, r.sectionTitle].filter(Boolean).join(", ")}</span>
        </>
      ),
    },
    { key: "answered", header: "Answered", sortable: true, align: "end" },
    { key: "failed", header: "Failed", sortable: true, align: "end" },
    { key: "failureRate", header: "Failure rate", sortable: true, render: (r) => <Meter value={r.failureRate} low /> },
    { key: "averageScore", header: "Average score", sortable: true, align: "end", render: (r) => pct(r.averageScore) },
    { key: "comments", header: "Comments", sortable: true, align: "end" },
  ];

  const data = result.data;
  return (
    <AnalyticsPage
      title="Dashboard"
      description="How each question was answered for the chosen filters."
      actions={
        canExport ? (
          <Link className="ga-button ga-button--secondary" to={pageLink(root, "export", detailSearch, { type: "answers" })}>
            Export
          </Link>
        ) : null
      }
    >
      <DashboardFigures />
      {result.status === "error" && !data ? (
        <ErrorPanel title="The questions could not be loaded" message={result.message} onRetry={result.reload} />
      ) : (
        <DataTable
          views={false}
          caption="Questions"
          columns={columns}
          rows={data?.items ?? []}
          getRowId={(r) => `${r.checklistId}:${r.questionId}`}
          page={data?.page ?? table.page}
          size={data?.size ?? table.size}
          total={data?.total ?? 0}
          sizeOptions={TABLE_SIZES}
          sort={table.sort ?? { key: "failureRate", direction: "desc" }}
          onChange={(next) => setTable({ page: next.page, size: next.size, sort: next.sort })}
          loading={result.status === "loading"}
          emptyState={<EmptyState title="No answers for these filters" description="Change the filters to see questions." />}
        />
      )}
    </AnalyticsPage>
  );
}
