import { useHost } from "@getaudits/host-contract";
import { DataTable, EmptyState, ErrorPanel, type Column } from "@getaudits/ui-kit";
import { Link } from "react-router";
import { analyticsFetch } from "../api/client";
import type { PageQuestionRow, QuestionRow } from "../api/generated/analytics/types.gen";
import { useFilters } from "../filters/useFilters";
import { pageLink } from "../home/panels";
import { AnalyticsPage } from "../shared/AnalyticsPage";
import { num, pct } from "../shared/format";
import { useTableParams } from "../shared/pageParams";
import { useResource } from "../shared/useResource";

const SORT_KEYS = ["questionText", "sectionTitle", "checklistName", "answered", "failed", "failureRate", "averageScore", "comments"] as const;

/** Questions for the filter, sorted by failure rate by default, paged on the server (FR-007-09). */
export function DashboardPage({ root }: { root: string }) {
  const { apiClient } = useHost();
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
        <Link to={pageLink(root, `dashboard/${r.checklistId}/${encodeURIComponent(r.questionId)}`, detailSearch)}>
          {r.questionText ?? "Untitled question"}
        </Link>
      ),
    },
    { key: "sectionTitle", header: "Section", sortable: true, render: (r) => r.sectionTitle ?? "" },
    { key: "checklistName", header: "Checklist", sortable: true, render: (r) => r.checklistName ?? "" },
    { key: "answered", header: "Answered", sortable: true, align: "end" },
    { key: "failed", header: "Failed", sortable: true, align: "end" },
    { key: "failureRate", header: "Failure rate", sortable: true, align: "end", render: (r) => pct(r.failureRate) },
    { key: "averageScore", header: "Average score", sortable: true, align: "end", render: (r) => num(r.averageScore) },
    { key: "comments", header: "Comments", sortable: true, align: "end" },
  ];

  const data = result.data;
  return (
    <AnalyticsPage root={root} title="Analytics dashboard" description="How each question was answered for the chosen filters.">
      {result.status === "error" && !data ? (
        <ErrorPanel title="The questions could not be loaded" message={result.message} onRetry={result.reload} />
      ) : (
        <DataTable
          caption="Questions"
          columns={columns}
          rows={data?.items ?? []}
          getRowId={(r) => `${r.checklistId}:${r.questionId}`}
          page={data?.page ?? table.page}
          size={data?.size ?? table.size}
          total={data?.total ?? 0}
          sort={table.sort ?? { key: "failureRate", direction: "desc" }}
          onChange={(next) => setTable({ page: next.page, size: next.size, sort: next.sort })}
          loading={result.status === "loading"}
          emptyState={<EmptyState title="No answers for these filters" description="Change the filters to see questions." />}
        />
      )}
    </AnalyticsPage>
  );
}
