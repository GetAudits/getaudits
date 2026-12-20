import { ErrorPanel, Spinner } from "@getaudits/ui-kit";
import { useEffect, useState } from "react";
import { Navigate } from "react-router";
import { useWorkflowsClient } from "../api/client";
import { isAbort, problemOf, unwrap, type ApiProblem } from "../api/errors";
import { recordApprovalApiWorkflowsApprovalsRecordKindRecordIdGet } from "../api/generated/workflows/sdk.gen";

/**
 * The latest approval of an audit or action. The audits and actions modules link here from
 * their "Pending approval" status, because a module never shows another module's screens.
 */
export function RecordApproval({ root, kind, recordId }: { root: string; kind: string; recordId: string }) {
  const client = useWorkflowsClient();
  const [target, setTarget] = useState<string | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [attempt, setAttempt] = useState(0);
  const valid = kind === "audit" || kind === "action";

  useEffect(() => {
    if (!valid) return;
    const controller = new AbortController();
    setError(null);
    unwrap(
      recordApprovalApiWorkflowsApprovalsRecordKindRecordIdGet({ client, signal: controller.signal, path: { kind: kind as "audit" | "action", record_id: recordId } }),
    ).then(
      (a) => setTarget(a.id),
      (err: unknown) => {
        if (!isAbort(err)) setError(problemOf(err));
      },
    );
    return () => controller.abort();
  }, [client, kind, recordId, valid, attempt]);

  if (!valid) return <ErrorPanel title="Approval not found" message="This link does not name an audit or an action." />;
  if (error) {
    const missing = error.status === 404;
    return (
      <ErrorPanel
        title={missing ? "No approval for this record" : "Could not open the approval"}
        message={missing ? "It has not needed approval." : error.message}
        code={missing ? undefined : error.code}
        onRetry={missing ? undefined : () => setAttempt((n) => n + 1)}
      />
    );
  }
  if (!target) return <Spinner label="Loading" />;
  return <Navigate replace to={`${root}approvals/${target}`} />;
}
