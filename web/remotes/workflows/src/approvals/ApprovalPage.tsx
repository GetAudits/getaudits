import { Button, ErrorPanel, FormErrors, PageHeader, Spinner, TextArea, useToast, type FormError } from "@getaudits/ui-kit";
import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router";
import { useWorkflowsClient } from "../api/client";
import { isAbort, problemOf, unwrap, type ApiProblem } from "../api/errors";
import {
  decideApiWorkflowsApprovalsApprovalIdDecisionPost,
  getApprovalApiWorkflowsApprovalsApprovalIdGet,
  signatureUploadApiWorkflowsApprovalsApprovalIdSignaturePost,
} from "../api/generated/workflows/sdk.gen";
import type { ApprovalOut, GetauditsWorkflowsRoutesApprovalsLevelOut as LevelOut } from "../api/generated/workflows/types.gen";
import { nameMap, names, usePicks, type Picks } from "../shared/picks";
import { PicksProblem } from "../shared/PicksProblem";
import { When } from "../shared/When";
import { SignaturePad, type SignatureMaker } from "./SignaturePad";
import { KIND_LABEL, recordHref, STATUS_LABEL, waited } from "./time";
import { postForm } from "./upload";

export type ApprovalPageProps = { root: string; approvalId: string };

function approversText(level: LevelOut, picks: Picks | null): string {
  const people = nameMap(picks?.users);
  const roles = nameMap(picks?.roles);
  const parts: string[] = [];
  if (level.approverUserIds.length) parts.push(names(level.approverUserIds, people, ""));
  if (level.approverRoleIds.length) parts.push(`role ${names(level.approverRoleIds, roles, "")}`);
  if (level.submitterManager) parts.push("the submitter's manager");
  return parts.join("; ") || "Nobody";
}

function levelState(a: ApprovalOut, position: number): string {
  if (a.status === "pending") return position < a.level ? "Done" : position === a.level ? "Current level" : "Waiting";
  if (a.status === "approved") return "Done";
  return position < a.level ? "Done" : position === a.level ? STATUS_LABEL[a.status] ?? a.status : "Not reached";
}

const DECISION_LABEL: Record<string, string> = { approved: "Approved", rejected: "Rejected", skipped: "Skipped" };

function Decide({ approval, onDone }: { approval: ApprovalOut; onDone: () => void }) {
  const client = useWorkflowsClient();
  const toast = useToast();
  const level = approval.chain.find((l) => l.position === approval.level);
  const needsSignature = Boolean(level?.requireSignature);
  const [comment, setComment] = useState("");
  const [signature, setSignature] = useState<SignatureMaker>(null);
  const [problems, setProblems] = useState<{ comment?: string; signature?: string; top?: string }>({});
  const [busy, setBusy] = useState<"approve" | "reject" | null>(null);

  async function decide(decision: "approve" | "reject") {
    const found: typeof problems = {};
    if (decision === "reject" && !comment.trim()) found.comment = "Give a reason for the rejection.";
    if (decision === "approve" && needsSignature && !signature) found.signature = "Sign before approving.";
    setProblems(found);
    if (Object.keys(found).length) return;
    setBusy(decision);
    try {
      let signatureKey: string | undefined;
      if (decision === "approve" && needsSignature && signature) {
        const image = await signature();
        const form = await unwrap(signatureUploadApiWorkflowsApprovalsApprovalIdSignaturePost({ client, path: { approval_id: approval.id } }));
        await postForm(form.url, form.fields as Record<string, string>, image, "signature.png");
        signatureKey = form.key;
      }
      await unwrap(
        decideApiWorkflowsApprovalsApprovalIdDecisionPost({
          client,
          path: { approval_id: approval.id },
          body: { decision, comment: comment.trim() || null, signatureKey: signatureKey ?? null },
        }),
      );
      toast.show({ tone: "success", message: decision === "approve" ? "Approved" : "Rejected" });
      setComment("");
      onDone();
    } catch (err) {
      const p = problemOf(err);
      if (p.code === "comment_required") setProblems({ comment: p.message });
      else if (p.code.startsWith("signature_")) setProblems({ signature: p.message });
      else setProblems({ top: err instanceof Error && !("problem" in err) ? err.message : p.message });
    } finally {
      setBusy(null);
    }
  }

  const errors: FormError[] = [
    problems.top ? { message: problems.top } : null,
    problems.comment ? { message: problems.comment, field: "decision-comment" } : null,
    problems.signature ? { message: problems.signature } : null,
  ].filter((e): e is FormError => e !== null);

  return (
    <section className="ga-workflows-decide" aria-labelledby="decide-heading">
      <h2 id="decide-heading">Your decision</h2>
      <FormErrors errors={errors} />
      <TextArea
        id="decision-comment"
        label="Comment"
        hint="Needed when you reject: the submitter sees it as the reason."
        maxLength={2000}
        disabled={busy !== null}
        value={comment}
        error={problems.comment}
        onChange={(e) => setComment(e.target.value)}
      />
      {needsSignature ? <SignaturePad onChange={(make) => setSignature(() => make)} error={problems.signature} disabled={busy !== null} /> : null}
      <div className="ga-workflows-decide__buttons">
        <Button variant="primary" loading={busy === "approve"} disabled={busy !== null} onClick={() => void decide("approve")}>
          Approve
        </Button>
        <Button variant="danger" loading={busy === "reject"} disabled={busy !== null} onClick={() => void decide("reject")}>
          Reject
        </Button>
      </div>
    </section>
  );
}

/** One approval: what it is about, its chain, its history with signatures, and the decision. */
export function ApprovalPage({ root, approvalId }: ApprovalPageProps) {
  const client = useWorkflowsClient();
  const { picks, error: picksError, retry: retryPicks } = usePicks(false);
  const [approval, setApproval] = useState<ApprovalOut | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setError(null);
    unwrap(getApprovalApiWorkflowsApprovalsApprovalIdGet({ client, signal: controller.signal, path: { approval_id: approvalId } })).then(setApproval, (err: unknown) => {
      if (!isAbort(err)) setError(problemOf(err));
    });
    return () => controller.abort();
  }, [client, approvalId, attempt]);

  const now = useMemo(() => new Date(), [approval]);
  if (error) return <ErrorPanel title="Could not open this approval" message={error.message} code={error.code} onRetry={() => setAttempt((n) => n + 1)} />;
  if (!approval) return <Spinner label="Loading" />;
  const kind = KIND_LABEL[approval.kind] ?? approval.kind;
  const pending = approval.status === "pending";

  return (
    <section className="ga-workflows ga-workflows-approval">
      <PageHeader
        title={`${kind} ${approval.reference}`.trim()}
        description={`${approval.workflowName}: ${STATUS_LABEL[approval.status] ?? approval.status}`}
        actions={
          <>
            <Link to={recordHref(approval.kind, approval.recordId)}>Open the {kind.toLowerCase()}</Link>
            <Link to={`${root}approvals`}>Back to pending approvals</Link>
          </>
        }
      />
      <dl className="ga-workflows-facts">
        <dt>Status</dt>
        <dd>
          {STATUS_LABEL[approval.status] ?? approval.status}
          {pending && approval.overdue ? <span className="ga-workflows-badge ga-workflows-badge--late"> Overdue</span> : null}
        </dd>
        <dt>Level</dt>
        <dd>
          {approval.level} of {approval.levels}
        </dd>
        <dt>Submitted by</dt>
        <dd>{approval.submittedByName ?? "Unknown"}</dd>
        <dt>Started</dt>
        <dd>
          <When value={approval.startedAt} />
        </dd>
        {pending ? (
          <>
            <dt>Waiting at this level</dt>
            <dd>{waited(approval.levelStartedAt, now)}</dd>
            <dt>Due</dt>
            <dd>
              <When value={approval.dueAt} />
            </dd>
          </>
        ) : approval.decidedAt ? (
          <>
            <dt>Ended</dt>
            <dd>
              <When value={approval.decidedAt} />
            </dd>
          </>
        ) : null}
      </dl>

      <h2 id="chain-heading">Approval levels</h2>
      {picksError ? <PicksProblem error={picksError} onRetry={retryPicks} /> : null}
      <ol className="ga-workflows-chain" aria-labelledby="chain-heading">
        {approval.chain.map((l) => (
          <li key={l.position} aria-current={pending && l.position === approval.level ? "step" : undefined}>
            <strong>Level {l.position}</strong>: {levelState(approval, l.position)}. {l.mode === "all" ? "Every approver" : "Any one approver"} of {approversText(l, picks)}, within {l.dueHours} hours
            {l.requireSignature ? ", with a signature" : ""}.
          </li>
        ))}
      </ol>

      <h2>History</h2>
      {approval.steps.length === 0 ? (
        <p>No decisions yet.</p>
      ) : (
        <div className="ga-data-table__scroll">
          <table className="ga-data-table">
            <caption className="ga-visually-hidden">Approval history</caption>
            <thead>
              <tr>
                <th scope="col">Level</th>
                <th scope="col">Approver</th>
                <th scope="col">Decision</th>
                <th scope="col">Comment</th>
                <th scope="col">When</th>
                <th scope="col">Signature</th>
              </tr>
            </thead>
            <tbody>
              {approval.steps.map((s) => (
                <tr key={s.id}>
                  <td>{s.level}</td>
                  <td>{s.approverName ?? "No approver"}</td>
                  <td>{DECISION_LABEL[s.decision] ?? s.decision}</td>
                  <td>{s.comment ?? ""}</td>
                  <td>
                    <When value={s.decidedAt} />
                  </td>
                  <td>{s.signatureUrl ? <img className="ga-workflows-signature" src={s.signatureUrl} alt={`Signature of ${s.approverName ?? "the approver"}`} /> : "None"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {approval.canDecide ? <Decide approval={approval} onDone={() => setAttempt((n) => n + 1)} /> : null}
      {pending && !approval.canDecide && approval.youApprove ? <p>You have approved this level. It moves on when the other approvers approve.</p> : null}
    </section>
  );
}
