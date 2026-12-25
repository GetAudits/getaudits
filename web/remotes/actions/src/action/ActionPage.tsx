import {
  Button,
  EmptyState,
  ErrorPanel,
  formatDate,
  formatInZone,
  PageHeader,
  Spinner,
  TextArea,
  TextField,
  useToast,
} from "@getaudits/ui-kit";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useParams } from "react-router";
import { useActionsClient } from "../api/client";
import { isAbort, problemOf, type ApiProblem } from "../api/errors";
import { SOURCE_LABEL, STATUS_LABEL } from "../list/actionsApi";
import { ApprovalState } from "../shared/approval";
import { fromZoneInput, toZoneInput } from "../shared/zoneTime";
import {
  decideExtension,
  evidenceCalls,
  loadAction,
  loadActivity,
  MISSING_NAMES,
  moves,
  RESOLUTION_FIELDS,
  resolutionBody,
  resolutionValues,
  type ActivityOut,
  type EvidenceOut,
  type ExtensionOut,
  type Loaded,
} from "./actionApi";
import { FILE_ACCEPT, fileProblem, PHOTO_ACCEPT, postForm, uploadEvidence } from "./evidenceFiles";
import { ReasonDialog } from "./ReasonDialog";

function when(iso: string | null | undefined, zone: string): ReactNode {
  if (!iso) return "None";
  const t = formatInZone(iso, zone);
  return t ? <time dateTime={t.iso}>{`${t.text} ${t.zoneName}`}</time> : iso;
}

const KIND_LABEL: Record<EvidenceOut["kind"], string> = { photo: "Photo", file: "PDF file", note: "Note" };
const EXTENSION_LABEL: Record<ExtensionOut["status"], string> = {
  pending: "Waiting for a decision",
  approved: "Approved",
  rejected: "Rejected",
};
const ACTIVITY_LABEL: Record<string, string> = {
  raise: "Raised",
  update: "Changed",
  start: "Started",
  resolution: "Saved the resolution",
  submit: "Submitted",
  close: "Closed",
  reject: "Rejected",
  reopen: "Reopened",
  archive: "Archived",
  restore: "Restored",
  evidence_add: "Added evidence",
  evidence_remove: "Removed evidence",
  extension_request: "Asked for a later due date",
  extension_approve: "Approved a later due date",
  extension_reject: "Refused a later due date",
};

type Dialog = "reject" | "reopen" | "archive" | "rejectExtension" | null;

export type ActionPageProps = {
  /** The module root, for example "/actions/". */
  root: string;
};

/**
 * One action (FR-006-17): details, the source audit and question, assignees, priority, due date
 * in the location's zone, evidence, the resolution, extension requests and activity, with only
 * the buttons the caller's access and the status allow (from `/abilities`).
 */
export function ActionPage({ root }: ActionPageProps) {
  const { actionId = "" } = useParams();
  const client = useActionsClient();
  const toast = useToast();
  const [data, setData] = useState<Loaded | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [busy, setBusy] = useState(false);
  const [missing, setMissing] = useState<string[]>([]);
  const [values, setValues] = useState<Record<string, string>>({});
  const [resolutionError, setResolutionError] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [uploads, setUploads] = useState<string[]>([]);
  const [dialog, setDialog] = useState<Dialog>(null);
  const [dialogError, setDialogError] = useState<string | undefined>();
  const [deciding, setDeciding] = useState<string | null>(null);
  const [newDue, setNewDue] = useState("");
  const [extensionReason, setExtensionReason] = useState("");
  const [extensionError, setExtensionError] = useState<string | null>(null);
  const [activity, setActivity] = useState<ActivityOut[] | null>(null);
  const missingRef = useRef<HTMLDivElement>(null);

  const reload = useCallback(
    async (signal?: AbortSignal) => {
      try {
        const loaded = await loadAction(client, actionId, signal);
        setData(loaded);
        setValues(resolutionValues(loaded.action.resolution));
        setError(null);
      } catch (err) {
        if (!isAbort(err)) setError(problemOf(err));
      }
    },
    [client, actionId],
  );

  useEffect(() => {
    const abort = new AbortController();
    setData(null);
    setActivity(null);
    void reload(abort.signal);
    return () => abort.abort();
  }, [reload]);

  useEffect(() => {
    if (missing.length) missingRef.current?.focus();
  }, [missing]);

  if (error && !data) {
    if (error.status === 404) {
      return <EmptyState title="Action not found" description="It may have been removed, or you may not have access to it." action={<Link to={root}>Go to actions</Link>} />;
    }
    return <ErrorPanel title="Could not load this action" message={error.message} code={error.code} onRetry={() => void reload()} />;
  }
  if (!data) return <Spinner label="Loading action" />;

  const { action, abilities, evidence, extensions } = data;
  const zone = action.timeZone;
  const go = moves(client, action.id);
  const files = evidenceCalls(client, action.id);
  const kept = evidence.filter((e) => e.state !== "removed");
  const required = new Set<string>(abilities.resolutionRequirements);

  /** Runs one move, shows the outcome and reloads; returns the problem when it failed. */
  const run = async (work: () => Promise<unknown>, done: string): Promise<ApiProblem | null> => {
    setBusy(true);
    try {
      await work();
      toast.show({ tone: "success", message: done });
      await reload();
      if (activity) setActivity((await loadActivity(client, action.id, 1)).items);
      return null;
    } catch (err) {
      const problem = problemOf(err);
      toast.show({ tone: "error", message: problem.message });
      return problem;
    } finally {
      setBusy(false);
    }
  };

  const saveResolution = async (): Promise<boolean> => {
    const { body, error: bad } = resolutionBody(values);
    setResolutionError(bad);
    if (bad) return false;
    return (await run(() => go.save(body), "Resolution saved")) === null;
  };

  const submit = async () => {
    setMissing([]);
    // Unsaved resolution text goes with the submit, so nothing typed is lost.
    if (abilities.work && JSON.stringify(values) !== JSON.stringify(resolutionValues(action.resolution))) {
      if (!(await saveResolution())) return;
    }
    const problem = await run(go.submit, `${action.number} submitted for review`);
    const details = problem?.details as { missing?: string[] } | undefined;
    if (problem?.code === "missing_items" && details?.missing) setMissing(details.missing);
  };

  const reasoned = async (reason: string) => {
    setDialogError(undefined);
    const work =
      dialog === "reject"
        ? () => go.reject(reason)
        : dialog === "reopen"
          ? () => go.reopen(reason)
          : dialog === "archive"
            ? () => go.archive(reason)
            : () => decideExtension(client, deciding!).reject(reason);
    const done =
      dialog === "reject"
        ? `${action.number} rejected; it goes back to its assignees`
        : dialog === "reopen"
          ? `${action.number} reopened`
          : dialog === "archive"
            ? `${action.number} archived`
            : "Request refused";
    const problem = await run(work, done);
    if (problem) setDialogError(problem.fieldErrors.reason ?? problem.message);
    else setDialog(null);
  };

  const addFiles = async (list: FileList | null) => {
    if (!list?.length) return;
    let count = kept.length;
    for (const file of Array.from(list)) {
      const why = fileProblem(file, count);
      if (why) {
        toast.show({ tone: "error", message: why });
        continue;
      }
      setUploads((u) => [...u, file.name]);
      try {
        await uploadEvidence({ add: files.add, post: postForm, complete: files.complete, remove: files.remove }, file);
        count += 1;
        toast.show({ tone: "success", message: `${file.name} added` });
      } catch (err) {
        toast.show({ tone: "error", message: err instanceof Error && !("problem" in err) ? err.message : problemOf(err).message });
      } finally {
        setUploads((u) => u.filter((n) => n !== file.name));
      }
    }
    await reload();
  };

  const open = async (item: EvidenceOut) => {
    try {
      const { url } = await files.link(item.id);
      window.open(url, "_blank", "noopener");
    } catch (err) {
      toast.show({ tone: "error", message: problemOf(err).message });
    }
  };

  const requestExtension = async () => {
    const at = fromZoneInput(newDue, zone);
    if (!at) {
      setExtensionError("Choose the new due date and time.");
      return;
    }
    if (extensionReason.trim().length < 3) {
      setExtensionError("Write a reason of at least 3 characters.");
      return;
    }
    setExtensionError(null);
    const problem = await run(() => go.requestExtension(at, extensionReason.trim()), "Request sent");
    if (problem) setExtensionError(problem.message);
    else {
      setNewDue("");
      setExtensionReason("");
    }
  };

  const showActivity = async () => {
    try {
      setActivity((await loadActivity(client, action.id, 1)).items);
    } catch (err) {
      toast.show({ tone: "error", message: problemOf(err).message });
    }
  };

  const buttons = (
    <>
      {abilities.start ? (
        <Button disabled={busy} onClick={() => void run(go.start, `${action.number} started`)}>
          {action.status === "rejected" ? "Start again" : "Start"}
        </Button>
      ) : null}
      {abilities.submit ? (
        <Button disabled={busy} onClick={() => void submit()}>
          Submit for review
        </Button>
      ) : null}
      {abilities.review ? (
        <>
          <Button disabled={busy} onClick={() => void run(go.close, `${action.number} closed`)}>
            Close action
          </Button>
          <Button variant="secondary" disabled={busy} onClick={() => setDialog("reject")}>
            Reject
          </Button>
        </>
      ) : null}
      {abilities.reopen ? (
        <Button variant="secondary" disabled={busy} onClick={() => setDialog("reopen")}>
          Reopen
        </Button>
      ) : null}
      {abilities.archive ? (
        <Button variant="ghost" disabled={busy} onClick={() => setDialog("archive")}>
          Archive
        </Button>
      ) : null}
      {abilities.restore ? (
        <Button variant="secondary" disabled={busy} onClick={() => void run(go.restore, `${action.number} restored`)}>
          Restore
        </Button>
      ) : null}
    </>
  );

  return (
    <article className="ga-actions-page" aria-busy={busy}>
      <p>
        <Link data-back to={root}>Back to actions</Link>
      </p>
      <PageHeader title={`${action.number}: ${action.title}`} description={action.archived ? "Archived: read only." : undefined} actions={buttons} />
      {missing.length ? (
        <div className="ga-actions-missing" role="alert" tabIndex={-1} ref={missingRef}>
          <p>Add these before submitting:</p>
          <ul>
            {missing.map((m) => (
              <li key={m}>{MISSING_NAMES[m] ?? m}</li>
            ))}
          </ul>
        </div>
      ) : null}

      <section aria-labelledby="ga-action-details">
        <h2 id="ga-action-details">Details</h2>
        <dl className="ga-facts">
          <div>
            <dt>Status</dt>
            <dd>
              {STATUS_LABEL[action.status]}
              {action.overdue ? <strong className="ga-actions-overdue"> (Overdue)</strong> : null}
            </dd>
          </div>
          {action.approvalStatus && action.approvalStatus !== "none" ? (
            <div>
              <dt>Approval</dt>
              <dd>
                <ApprovalState status={action.approvalStatus} recordId={action.id} />
              </dd>
            </div>
          ) : null}
          <div>
            <dt>Priority</dt>
            <dd>{action.priority?.label ?? "None"}</dd>
          </div>
          <div>
            <dt>Due</dt>
            <dd>{when(action.dueAt, zone)}</dd>
          </div>
          <div>
            <dt>Action type</dt>
            <dd>{action.actionType}</dd>
          </div>
          <div>
            <dt>Source</dt>
            <dd>{SOURCE_LABEL[action.source]}</dd>
          </div>
          <div>
            <dt>Company</dt>
            <dd>{action.companyName}</dd>
          </div>
          <div>
            <dt>Location</dt>
            <dd>{action.locationName}</dd>
          </div>
          <div>
            <dt>Assignees</dt>
            <dd>{action.assignees.length ? action.assignees.map((a) => a.name + (a.email ? ` (${a.email})` : "")).join(", ") : "Nobody"}</dd>
          </div>
          <div>
            <dt>Raised</dt>
            <dd>
              {when(action.raisedAt, zone)} by {action.raisedByName}
            </dd>
          </div>
          {action.submittedAt ? (
            <div>
              <dt>Submitted</dt>
              <dd>
                {when(action.submittedAt, zone)} by {action.submittedByName ?? "Unknown"}
              </dd>
            </div>
          ) : null}
          {action.closedAt ? (
            <div>
              <dt>Closed</dt>
              <dd>
                {when(action.closedAt, zone)} by {action.closedByName ?? "Unknown"}
              </dd>
            </div>
          ) : null}
          {action.status === "rejected" && action.rejectedReason ? (
            <div>
              <dt>Rejected because</dt>
              <dd>{action.rejectedReason}</dd>
            </div>
          ) : null}
          {action.reopenedCount ? (
            <div>
              <dt>Reopened</dt>
              <dd>{action.reopenedCount === 1 ? "Once" : `${action.reopenedCount} times`}</dd>
            </div>
          ) : null}
          {action.repeatOf ? (
            <div>
              <dt>Repeat</dt>
              <dd>
                <Link to={`${root}${action.repeatOf}`}>Earlier action on this question</Link>
              </dd>
            </div>
          ) : null}
        </dl>
        {action.description ? <p className="ga-actions-description">{action.description}</p> : null}
      </section>

      {action.auditId ? (
        <section aria-labelledby="ga-action-source">
          <h2 id="ga-action-source">Source audit</h2>
          <dl className="ga-facts">
            <div>
              <dt>Report no.</dt>
              <dd>
                <Link to={`/audits/${action.auditId}`}>{action.reportNo ?? "Open the audit"}</Link>
              </dd>
            </div>
            <div>
              <dt>Checklist</dt>
              <dd>{action.checklistName ?? "None"}</dd>
            </div>
            <div>
              <dt>Audit date</dt>
              <dd>{action.auditDate ? formatDate(action.auditDate) : "None"}</dd>
            </div>
            <div>
              <dt>Question</dt>
              <dd>{action.questionText ?? "None"}</dd>
            </div>
          </dl>
        </section>
      ) : null}

      <section aria-labelledby="ga-action-resolution">
        <h2 id="ga-action-resolution">Resolution</h2>
        {abilities.work ? (
          <form
            className="ga-actions-form"
            onSubmit={(e) => {
              e.preventDefault();
              void saveResolution();
            }}
          >
            {RESOLUTION_FIELDS.map((f) =>
              f.key === "estimated_cost" ? (
                <TextField
                  key={f.key}
                  label={f.label}
                  type="number"
                  min={0}
                  step="0.01"
                  inputMode="decimal"
                  required={required.has(f.key)}
                  value={values[f.key] ?? ""}
                  onChange={(e) => {
                    const typed = e.target.value;
                    setValues((v) => ({ ...v, [f.key]: typed }));
                  }}
                />
              ) : (
                <TextArea
                  key={f.key}
                  label={f.label}
                  required={required.has(f.key)}
                  maxLength={4000}
                  value={values[f.key] ?? ""}
                  onChange={(e) => {
                    const typed = e.target.value;
                    setValues((v) => ({ ...v, [f.key]: typed }));
                  }}
                />
              ),
            )}
            {resolutionError ? (
              <p className="ga-actions-error" role="alert">
                {resolutionError}
              </p>
            ) : null}
            <div>
              <Button type="submit" variant="secondary" disabled={busy}>
                Save resolution
              </Button>
            </div>
          </form>
        ) : (
          <dl className="ga-facts">
            {RESOLUTION_FIELDS.filter((f) => values[f.key]).map((f) => (
              <div key={f.key}>
                <dt>{f.label}</dt>
                <dd>{values[f.key]}</dd>
              </div>
            ))}
            {RESOLUTION_FIELDS.every((f) => !values[f.key]) ? <p>No resolution yet.</p> : null}
          </dl>
        )}
      </section>

      <section aria-labelledby="ga-action-evidence">
        <h2 id="ga-action-evidence">Evidence</h2>
        {abilities.evidenceRequirements.length ? (
          <p className="ga-actions-hint">Needed before submitting: {abilities.evidenceRequirements.map((k) => MISSING_NAMES[k]).join(", ")}.</p>
        ) : null}
        {kept.length ? (
          <ul className="ga-actions-evidence">
            {kept.map((item) => (
              <li key={item.id}>
                <span>{KIND_LABEL[item.kind]}</span>{" "}
                {item.kind === "note" ? (
                  <span>{item.note}</span>
                ) : item.state === "stored" ? (
                  <Button variant="ghost" size="sm" onClick={() => void open(item)}>
                    Open {item.fileName}
                  </Button>
                ) : (
                  <span>{item.fileName} (upload not finished)</span>
                )}{" "}
                <span className="ga-actions-hint">
                  {item.addedByName}, {when(item.addedAt, zone)}
                </span>
                {abilities.work ? (
                  <Button
                    variant="ghost"
                    size="sm"
                    disabled={busy}
                    aria-label={`Remove ${item.kind === "note" ? "note" : item.fileName}`}
                    onClick={() => void run(() => files.remove(item.id), "Evidence removed")}
                  >
                    Remove
                  </Button>
                ) : null}
              </li>
            ))}
          </ul>
        ) : (
          <p>No evidence yet.</p>
        )}
        {abilities.work ? (
          <div className="ga-actions-form">
            <TextArea label="Note" maxLength={4000} value={note} onChange={(e) => setNote(e.target.value)} />
            <div>
              <Button
                variant="secondary"
                size="sm"
                disabled={busy || !note.trim()}
                onClick={() =>
                  void run(() => files.addNote(note.trim()), "Note added").then((p) => {
                    if (!p) setNote("");
                  })
                }
              >
                Add note
              </Button>
            </div>
            <label className="ga-actions-file">
              Add photos
              <input type="file" accept={PHOTO_ACCEPT} multiple onChange={(e) => void addFiles(e.target.files).then(() => (e.target.value = ""))} />
            </label>
            <label className="ga-actions-file">
              Add PDF files
              <input type="file" accept={FILE_ACCEPT} multiple onChange={(e) => void addFiles(e.target.files).then(() => (e.target.value = ""))} />
            </label>
            {uploads.length ? <p role="status">Uploading {uploads.join(", ")}</p> : null}
          </div>
        ) : null}
      </section>

      <section aria-labelledby="ga-action-extensions">
        <h2 id="ga-action-extensions">Due date extensions</h2>
        {extensions.length ? (
          <ul className="ga-actions-extensions">
            {extensions.map((x) => (
              <li key={x.id}>
                <p>
                  {x.requestedByName} asked for {when(x.requestedDueAt, zone)}: {x.reason}
                </p>
                <p>
                  {EXTENSION_LABEL[x.status]}
                  {x.decidedByName ? ` by ${x.decidedByName}` : ""}
                  {x.decisionNote ? `: ${x.decisionNote}` : ""}
                </p>
                {x.status === "pending" && abilities.decideExtensions ? (
                  <div className="ga-actions-buttons">
                    <Button
                      size="sm"
                      disabled={busy}
                      onClick={() => void run(() => decideExtension(client, x.id).approve(""), "New due date approved")}
                    >
                      Approve
                    </Button>
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={busy}
                      onClick={() => {
                        setDeciding(x.id);
                        setDialog("rejectExtension");
                      }}
                    >
                      Refuse
                    </Button>
                  </div>
                ) : null}
              </li>
            ))}
          </ul>
        ) : (
          <p>No requests.</p>
        )}
        {abilities.pendingExtension && !abilities.decideExtensions ? <p>A request is waiting for a decision; only one can wait at a time.</p> : null}
        {abilities.requestExtension ? (
          <div className="ga-actions-form">
            <TextField
              label={`New due date (${zone})`}
              type="datetime-local"
              value={newDue}
              min={action.dueAt ? toZoneInput(action.dueAt, zone) : undefined}
              onChange={(e) => setNewDue(e.target.value)}
            />
            <TextArea label="Reason" maxLength={1000} value={extensionReason} onChange={(e) => setExtensionReason(e.target.value)} />
            {extensionError ? (
              <p className="ga-actions-error" role="alert">
                {extensionError}
              </p>
            ) : null}
            <div>
              <Button variant="secondary" size="sm" disabled={busy} onClick={() => void requestExtension()}>
                Ask for a later due date
              </Button>
            </div>
          </div>
        ) : null}
      </section>

      <section aria-labelledby="ga-action-activity">
        <h2 id="ga-action-activity">Activity</h2>
        {activity ? (
          activity.length ? (
            <ol className="ga-actions-activity">
              {activity.map((a) => (
                <li key={a.id}>
                  <span>{ACTIVITY_LABEL[a.action] ?? a.action}</span> <span>{a.userName ?? "GetAudits"}</span>{" "}
                  <span className="ga-actions-hint">{when(a.at, zone)}</span>
                </li>
              ))}
            </ol>
          ) : (
            <p>No activity yet.</p>
          )
        ) : (
          <Button variant="secondary" size="sm" onClick={() => void showActivity()}>
            Show activity
          </Button>
        )}
      </section>

      <ReasonDialog
        open={dialog === "reject"}
        title={`Reject ${action.number}`}
        label="Why is it rejected?"
        confirmLabel="Reject"
        max={500}
        busy={busy}
        error={dialogError}
        tone="danger"
        onSubmit={(r) => void reasoned(r)}
        onClose={() => setDialog(null)}
      />
      <ReasonDialog
        open={dialog === "reopen"}
        title={`Reopen ${action.number}`}
        label="Why is it reopened?"
        confirmLabel="Reopen"
        max={500}
        busy={busy}
        error={dialogError}
        onSubmit={(r) => void reasoned(r)}
        onClose={() => setDialog(null)}
      />
      <ReasonDialog
        open={dialog === "archive"}
        title={`Archive ${action.number}`}
        label="Reason"
        confirmLabel="Archive"
        required={false}
        max={500}
        busy={busy}
        error={dialogError}
        tone="danger"
        onSubmit={(r) => void reasoned(r)}
        onClose={() => setDialog(null)}
      />
      <ReasonDialog
        open={dialog === "rejectExtension"}
        title="Refuse the later due date"
        label="Why is it refused?"
        confirmLabel="Refuse"
        max={1000}
        busy={busy}
        error={dialogError}
        onSubmit={(r) => void reasoned(r)}
        onClose={() => setDialog(null)}
      />
    </article>
  );
}
