import { ErrorPanel, formatDate, Score, PageHeader, Spinner } from "@getaudits/ui-kit";
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { useAuditsClient } from "../api/client";
import { isAbort, problemOf, unwrap, type ApiProblem } from "../api/errors";
import { groupRunApiAuditsGroupRunsGroupRefGet } from "../api/generated/audits/sdk.gen";
import type { GroupRunOut } from "../api/generated/audits/types.gen";

export type GroupRunPageProps = { root: string };

/**
 * One group audit start (FR-009-28): its audits in the group's order, each answered and
 * submitted on its own, and the group shown as done once all are submitted.
 */
export function GroupRunPage({ root }: GroupRunPageProps) {
  const audits = useAuditsClient();
  const { groupRef = "" } = useParams();
  const [run, setRun] = useState<GroupRunOut | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    const abort = new AbortController();
    setError(null);
    unwrap(groupRunApiAuditsGroupRunsGroupRefGet({ client: audits, signal: abort.signal, path: { group_ref: groupRef } })).then(setRun, (err) => {
      if (!isAbort(err)) setError(problemOf(err));
    });
    return () => abort.abort();
  }, [audits, groupRef, reloadKey]);

  const back = <Link data-back to={root}>Back to audits</Link>;
  if (error) {
    return (
      <>
        <PageHeader title="Group audit" actions={back} />
        <ErrorPanel title="Could not load the group audit" message={error.message} code={error.code} onRetry={() => setReloadKey((k) => k + 1)} />
      </>
    );
  }
  if (!run) return <Spinner label="Loading" />;
  const submitted = run.audits.filter((a) => a.status === "submitted").length;
  return (
    <>
      <PageHeader title={run.groupName} actions={back} />
      <p>
        {run.locationName}, {formatDate(run.auditDate)}.{" "}
        <strong>{run.done ? "Done: all audits submitted" : `${submitted} of ${run.audits.length} submitted`}</strong>
      </p>
      <table className="ga-table">
        <caption>Audits in this group</caption>
        <thead>
          <tr>
            <th scope="col">Checklist</th>
            <th scope="col">Report</th>
            <th scope="col">Status</th>
            <th scope="col">Score</th>
          </tr>
        </thead>
        <tbody>
          {run.audits.map((a) => (
            <tr key={a.id}>
              <td>
                <Link to={`${root}${a.id}`}>{a.checklistName}</Link>
              </td>
              <td>{a.reportNo}</td>
              <td>{a.archived ? "Archived" : a.status === "submitted" ? "Submitted" : "In progress"}</td>
              <td>{a.percentage === null ? "" : <Score size="sm" value={a.percentage} marks={a.marks} />}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
