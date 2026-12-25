import { useHost } from "@getaudits/host-contract";
import { EmptyState, ErrorPanel, Pagination, Spinner } from "@getaudits/ui-kit";
import { BarChart } from "@getaudits/ui-parts/charts";
import { Link, useParams } from "react-router";
import { analyticsFetch } from "../api/client";
import type { QuestionDetail } from "../api/generated/analytics/types.gen";
import { useFilters } from "../filters/useFilters";
import { pageLink } from "../home/panels";
import { AnalyticsPage } from "../shared/AnalyticsPage";
import { day, num, pct } from "../shared/format";
import { useTableParams } from "../shared/pageParams";
import { useResource } from "../shared/useResource";

/** One question: its answer distribution and its comments, newest first (FR-007-10). */
export function QuestionPage({ root }: { root: string }) {
  const { apiClient } = useHost();
  const { checklistId = "", questionId = "" } = useParams();
  const { query, search } = useFilters();
  const [table, setTable] = useTableParams([], [20]);
  const path = `/dashboard/questions/${encodeURIComponent(checklistId)}/${encodeURIComponent(questionId)}`;
  const q = query({ page: String(table.page), size: "20" });
  const result = useResource((signal) => analyticsFetch<QuestionDetail>(apiClient, path, { query: q, signal }), `${path}${q}`);
  const back = (() => {
    const params = new URLSearchParams(search);
    params.delete("page");
    return pageLink(root, "dashboard", params.toString());
  })();
  const d = result.data;

  return (
    <AnalyticsPage title={d?.questionText ?? "Question"} description={d ? [d.sectionTitle, d.checklistName].filter(Boolean).join(" · ") : undefined}>
      <p>
        <Link data-back to={back}>Back to the dashboard</Link>
      </p>
      {result.status === "error" && !d ? (
        <ErrorPanel title="The question could not be loaded" message={result.message} onRetry={result.reload} />
      ) : !d ? (
        <Spinner label="Loading the question" />
      ) : (
        <>
          <dl className="an-figures">
            <div className="an-figures__item"><dt>Answered</dt><dd>{d.answered}</dd></div>
            <div className="an-figures__item"><dt>Failed</dt><dd>{d.failed}</dd></div>
            <div className="an-figures__item"><dt>Not applicable</dt><dd>{d.notApplicable}</dd></div>
            <div className="an-figures__item"><dt>Failure rate</dt><dd>{pct(d.failureRate)}</dd></div>
            <div className="an-figures__item"><dt>Average score</dt><dd>{num(d.averageScore)}</dd></div>
          </dl>
          <BarChart
            title="Answers"
            labelHeader="Answer"
            valueLabel="Times picked"
            data={d.distribution.map((c) => ({ label: `${c.label} (${pct(c.share)})`, value: c.count }))}
          />
          <h2>Comments</h2>
          {d.comments.items.length === 0 ? (
            <EmptyState title="No comments for these filters" />
          ) : (
            <>
              <ul className="an-comments">
                {d.comments.items.map((c, i) => (
                  <li key={`${c.auditId}-${i}`}>
                    <p>{c.comment}</p>
                    <p className="an-notice">
                      <Link to={`/audits/${c.auditId}`}>{c.reportNo}</Link>
                      {c.locationName ? ` · ${c.locationName}` : ""} · {day(c.auditDate)}
                    </p>
                  </li>
                ))}
              </ul>
              <Pagination
                page={d.comments.page}
                size={d.comments.size}
                total={d.comments.total}
                sizeOptions={[20]}
                label="Comment pages"
                onChange={(page) => setTable({ page, size: 20, sort: null })}
              />
            </>
          )}
        </>
      )}
    </AnalyticsPage>
  );
}
