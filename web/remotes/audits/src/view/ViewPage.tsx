import { useCan } from "@getaudits/host-contract";
import { Button, Dialog, ErrorPanel, formatDate, Score, PageHeader, Spinner, formatInZone, useToast } from "@getaudits/ui-kit";
import { marks, visibleQuestions } from "@getaudits/checklist";
import { useEffect, useId, useMemo, useState } from "react";
import { Link } from "react-router";
import { GroupAndPerson } from "../shared/GroupAndPerson";
import { QuestionActions, useAuditActions } from "../actions/auditActions";
import { useAuditsClient } from "../api/client";
import { isAbort, problemOf, unwrap, type ApiProblem } from "../api/errors";
import {
  activityApiAuditsAuditsAuditIdActivityGet,
  archiveApiAuditsAuditsAuditIdArchivePost,
  reopenApiAuditsAuditsAuditIdReopenPost,
  restoreApiAuditsAuditsAuditIdRestorePost,
} from "../api/generated/audits/sdk.gen";
import type { ActivityOut, AuditOut } from "../api/generated/audits/types.gen";
import { ACTIONS } from "../features";
import { RATING_LABEL } from "../list/auditsApi";
import { ApprovalState } from "../shared/approval";
import { Attachments } from "../run/attachments/Attachments";
import type { AttachmentsApi } from "../run/attachments/useAttachments";
import { contentOf, entriesOf, sectionTitle, pageTitle, valuesOf, type RunBox } from "../run/runModel";
import { Seal } from "./Seal";
import { activityText, answerText, boxScore, isFailed } from "./viewModel";

type Pending = "reopen" | "archive" | null;

/** Reason form for reopen (required, 3 to 500) and archive (optional, up to 500). */
function ReasonDialog({
  open,
  title,
  required,
  confirmLabel,
  busy,
  error,
  onCancel,
  onConfirm,
}: {
  open: boolean;
  title: string;
  required: boolean;
  confirmLabel: string;
  busy: boolean;
  error: string | null;
  onCancel: () => void;
  onConfirm: (reason: string) => void;
}) {
  const id = useId();
  const [reason, setReason] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  useEffect(() => {
    if (open) {
      setReason("");
      setProblem(null);
    }
  }, [open]);
  const shown = problem ?? error;
  return (
    <Dialog
      open={open}
      title={title}
      onClose={onCancel}
      dismissDisabled={busy}
      footer={
        <>
          <Button variant="secondary" onClick={onCancel} disabled={busy}>
            Cancel
          </Button>
          <Button
            loading={busy}
            onClick={() => {
              const text = reason.trim();
              if (required && text.length < 3) return setProblem("Enter a reason of at least 3 characters.");
              onConfirm(text);
            }}
          >
            {confirmLabel}
          </Button>
        </>
      }
    >
      <label htmlFor={`${id}-reason`} className="ga-field__label">
        {required ? "Reason (required)" : "Reason (optional)"}
      </label>
      <textarea
        id={`${id}-reason`}
        className="ga-input"
        rows={3}
        maxLength={500}
        value={reason}
        aria-invalid={shown ? true : undefined}
        aria-describedby={shown ? `${id}-problem` : undefined}
        onChange={(e) => setReason(e.target.value)}
      />
      {shown ? (
        <p id={`${id}-problem`} className="ga-field__error" role="alert">
          {shown}
        </p>
      ) : null}
    </Dialog>
  );
}

function Activity({ auditId, zone }: { auditId: string; zone: string }) {
  const client = useAuditsClient();
  const [items, setItems] = useState<ActivityOut[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    const abort = new AbortController();
    setLoading(true);
    unwrap(activityApiAuditsAuditsAuditIdActivityGet({ client, signal: abort.signal, path: { audit_id: auditId }, query: { page, size: 25 } })).then(
      (out) => {
        setItems((prev) => (page === 1 ? out.items : [...prev, ...out.items]));
        setTotal(out.total);
        setLoading(false);
      },
      (err) => {
        if (!isAbort(err)) {
          setError(problemOf(err));
          setLoading(false);
        }
      },
    );
    return () => abort.abort();
  }, [client, auditId, page]);
  if (error) return <ErrorPanel title="Could not load the activity" message={error.message} onRetry={() => (setError(null), setPage(1))} />;
  return (
    <div className="ga-audits-activity">
      <ol className="ga-audits-activity__list">
        {items.map((item) => {
          const text = activityText(item);
          return (
            <li key={item.id}>
              <span className="ga-audits-activity__when">{formatInZone(item.at, zone)?.text ?? item.at}</span>
              <span>{`${item.userName ?? "System"}: ${text.what}`}</span>
              {text.detail ? <span className="ga-audits-activity__detail">{text.detail}</span> : null}
            </li>
          );
        })}
      </ol>
      {loading ? <Spinner label="Loading activity" size="sm" /> : null}
      {!loading && items.length < total ? (
        <Button variant="secondary" onClick={() => setPage((p) => p + 1)}>
          Show more
        </Button>
      ) : null}
      {!loading && items.length === 0 ? <p>No activity yet.</p> : null}
    </div>
  );
}

export type ViewPageProps = {
  audit: AuditOut;
  root: string;
  attachments: AttachmentsApi;
  /** The audit after an action, for the parent to show (a reopened audit opens for answering). */
  onChanged: (audit: AuditOut) => void;
  /** True right after this person submitted it: shows the seal (014 T12). */
  sealed?: boolean;
};

/** A submitted or archived audit, read only (005 T16; FR-005-19 to 21, 27). */
export function ViewPage({ audit, root, attachments, onChanged, sealed = false }: ViewPageProps) {
  const client = useAuditsClient();
  const toast = useToast();
  const canReopen = useCan(ACTIONS.reopen);
  const canArchive = useCan(ACTIONS.archive);
  const [pending, setPending] = useState<Pending>(null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [showActivity, setShowActivity] = useState(false);
  const content = useMemo(() => contentOf(audit), [audit]);
  const entries = useMemo(() => entriesOf(audit), [audit]);
  const shown = useMemo(() => new Set(visibleQuestions(content, valuesOf(entries)).map((q) => q.id)), [content, entries]);
  const zone = audit.location.timeZone;
  const auditActions = useAuditActions(audit);

  const act = async (run: () => Promise<AuditOut>, done: string) => {
    setBusy(true);
    setActionError(null);
    try {
      const out = await run();
      setPending(null);
      toast.show({ message: done, tone: "success" });
      onChanged(out);
    } catch (err) {
      setActionError(problemOf(err).message);
    } finally {
      setBusy(false);
    }
  };
  const path = { audit_id: audit.id };

  const renderBox = (box: RunBox, level: 2 | 3) => {
    const questions = (box.questions ?? []).filter((q) => shown.has(q.id));
    if (questions.length === 0) return null;
    const Heading = level === 2 ? "h3" : "h4";
    const s = boxScore(content, entries, box);
    return (
      <section key={box.id} className="ga-audits-run__section" aria-label={sectionTitle(box)}>
        <Heading>
          {sectionTitle(box)}
          {s ? <span className="ga-audits-view__section-score">{` ${s.score} of ${s.max}${s.percentage === null ? "" : ` (${s.percentage}%)`}`}</span> : null}
        </Heading>
        <dl className="ga-audits-view__answers">
          {questions.map((q) => {
            const entry = entries[q.id];
            const failed = isFailed(q, entry?.value);
            return (
              <div key={q.id} className={failed ? "ga-audits-view__answer ga-audits-view__answer--failed" : "ga-audits-view__answer"}>
                <dt>{q.text?.trim() || "Untitled question"}</dt>
                <dd>
                  {failed ? <strong className="ga-audits-view__failed">Failed: </strong> : null}
                  {answerText(q, entry?.value)}
                  {entry?.note ? <p className="ga-audits-view__note">{`Note: ${entry.note}`}</p> : null}
                  <Attachments questionId={q.id} label={q.text?.trim() || "Untitled question"} api={attachments} readOnly />
                  <QuestionActions ctl={auditActions} question={{ id: q.id, text: q.text?.trim() || "Untitled question" }} />
                </dd>
              </div>
            );
          })}
        </dl>
      </section>
    );
  };

  const submitted = audit.submittedAt ? formatInZone(audit.submittedAt, zone)?.text : null;
  const statusText = audit.archived ? (audit.status === "submitted" ? "Archived (was submitted)" : "Archived (was in progress)") : "Submitted";
  return (
    <div className="ga-audits-view">
      <PageHeader
        title={`${audit.checklistName} (version ${audit.versionNumber})`}
        description={`${audit.reportNo} · ${audit.location.name} · ${formatDate(audit.auditDate)} · ${audit.auditorName}`}
        actions={<Link data-back to={root}>Back to audits</Link>}
      />
      {sealed && audit.status === "submitted" ? <Seal when={submitted} auditorName={audit.auditorName} reportNo={audit.reportNo} /> : null}
      <GroupAndPerson root={root} audit={audit} />
      {auditActions.notice}
      <dl className="ga-audits-view__summary">
        {audit.status === "submitted" ? (
          <div className="ga-audits-view__score">
                <dt>Score</dt>
                <dd>
                  <Score
                    size="lg"
                    value={audit.percentage}
                    marks={marks(content, valuesOf(entries))}
                    detail={audit.maxScore > 0 ? `${audit.score} of ${audit.maxScore}` : undefined}
                  />
                </dd>
              </div>
        ) : null}
        <div>
          <dt>Status</dt>
          <dd>{statusText}</dd>
        </div>
        {submitted ? (
          <div>
            <dt>Submitted</dt>
            <dd>{submitted}</dd>
          </div>
        ) : null}
        {audit.archived && audit.archiveReason ? (
          <div>
            <dt>Archive reason</dt>
            <dd>{audit.archiveReason}</dd>
          </div>
        ) : null}
        {audit.status === "submitted" ? (
          <>
            <div>
              <dt>Rating</dt>
              <dd className={`ga-audits-rating ga-audits-rating--${audit.rating}`}>{RATING_LABEL[audit.rating]}</dd>
            </div>
            <div>
              <dt>Failed answers</dt>
              <dd>{audit.failedCount}</dd>
            </div>
          </>
        ) : null}
        {audit.approvalStatus && audit.approvalStatus !== "none" ? (
          <div>
            <dt>Approval</dt>
            <dd>
              <ApprovalState status={audit.approvalStatus} recordId={audit.id} />
            </dd>
          </div>
        ) : null}
        {audit.reopenedCount > 0 ? (
          <div>
            <dt>Reopened</dt>
            <dd>{audit.reopenedCount === 1 ? "once" : `${audit.reopenedCount} times`}</dd>
          </div>
        ) : null}
      </dl>
      <div className="ga-audits-view__actions">
        {canReopen && audit.status === "submitted" && !audit.archived ? <Button onClick={() => setPending("reopen")}>Reopen</Button> : null}
        {canArchive && !audit.archived ? (
          <Button variant="secondary" onClick={() => setPending("archive")}>
            Archive
          </Button>
        ) : null}
        {canArchive && audit.archived ? (
          <Button
            variant="secondary"
            loading={busy}
            onClick={() => void act(() => unwrap(restoreApiAuditsAuditsAuditIdRestorePost({ client, path })), "Audit restored")}
          >
            Restore
          </Button>
        ) : null}
        <Button variant="secondary" aria-expanded={showActivity} onClick={() => setShowActivity((v) => !v)}>
          {showActivity ? "Hide activity" : "Activity"}
        </Button>
      </div>
      {actionError && pending === null ? (
        <p className="ga-field__error" role="alert">
          {actionError}
        </p>
      ) : null}
      {showActivity ? (
        <section aria-label="Activity">
          <h2>Activity</h2>
          <Activity auditId={audit.id} zone={zone} />
        </section>
      ) : null}
      {content.pages.map((p, i) => (
        <section key={p.id} aria-label={pageTitle(p, i)}>
          <h2>{pageTitle(p, i)}</h2>
          {(p.sections ?? []).map((s) => (
            <div key={s.id}>
              {renderBox(s, 2)}
              {(s.subsections ?? []).map((b) => renderBox(b, 3))}
            </div>
          ))}
        </section>
      ))}
      <ReasonDialog
        open={pending === "reopen"}
        title="Reopen audit"
        required
        confirmLabel="Reopen"
        busy={busy}
        error={pending === "reopen" ? actionError : null}
        onCancel={() => (setPending(null), setActionError(null))}
        onConfirm={(reason) => void act(() => unwrap(reopenApiAuditsAuditsAuditIdReopenPost({ client, path, body: { reason } })), "Audit reopened")}
      />
      <ReasonDialog
        open={pending === "archive"}
        title="Archive audit"
        required={false}
        confirmLabel="Archive"
        busy={busy}
        error={pending === "archive" ? actionError : null}
        onCancel={() => (setPending(null), setActionError(null))}
        onConfirm={(reason) =>
          void act(() => unwrap(archiveApiAuditsAuditsAuditIdArchivePost({ client, path, body: reason ? { reason } : {} })), "Audit archived")
        }
      />
      {auditActions.dialog}
    </div>
  );
}
