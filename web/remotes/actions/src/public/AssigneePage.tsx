import { Button, Dialog, EmptyState, ErrorPanel, PageHeader, Spinner, TextArea, TextField } from "@getaudits/ui-kit";
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";
import "../actions.css";
import { MISSING_NAMES, RESOLUTION_FIELDS, resolutionBody, resolutionValues } from "../action/actionApi";
import { FILE_ACCEPT, fileProblem, PHOTO_ACCEPT, postForm, uploadEvidence } from "../action/evidenceFiles";
import { ApiFailure, isAbort, problemOf, type ApiProblem } from "../api/errors";
import { STATUS_LABEL } from "../list/actionsApi";
import { Tabs } from "@getaudits/ui-kit";
import { timeText } from "../shared/timeText";
import { fromZoneInput } from "../shared/zoneTime";
import {
  createPublicClient,
  emailProblem,
  INVALID_CODE_TEXT,
  publicCalls,
  SESSION_ENDED_TEXT,
  tenantFromSearch,
  type EvidenceOut,
  type PublicActionOut,
  type PublicCalls,
} from "./publicApi";

type Phase = "email" | "code" | "in";

/** True when a refusal means the session is gone and the person must sign in again. */
function sessionEnded(p: ApiProblem): boolean {
  return p.status === 401 && p.code !== "invalid_code";
}

/**
 * The page for people outside GetAudits who were assigned an action by email (FR-006-21, 22).
 * The host shows it at `/assignee` without sign-in (plan A21); the organisation comes from the
 * emailed link. Sign-in is an emailed 6-digit code; the session token stays in memory only.
 */
export default function AssigneePage() {
  const tenant = useMemo(() => tenantFromSearch(window.location.search), []);
  const token = useRef<string | null>(null);
  const calls = useMemo(() => publicCalls(createPublicClient(() => token.current)), []);
  const [phase, setPhase] = useState<Phase>("email");
  const [email, setEmail] = useState("");
  const [notice, setNotice] = useState<string | null>(null);

  const ended = useCallback((message = SESSION_ENDED_TEXT) => {
    token.current = null;
    setPhase("email");
    setNotice(message);
  }, []);

  if (!tenant) {
    return (
      <main className="ga-assignee">
        <PageHeader title="Your actions" />
        <EmptyState
          title="Open the link from your email"
          description="This page needs the link from the email that told you about your action. Open that email and select its link."
        />
      </main>
    );
  }

  if (phase !== "in") {
    return (
      <main className="ga-assignee">
        <PageHeader title="Your actions" description="Sign in with a code we send to your email address." />
        {notice ? (
          <p className="ga-assignee__notice" role="status">
            {notice}
          </p>
        ) : null}
        <SignIn
          calls={calls}
          tenant={tenant}
          email={email}
          onEmail={setEmail}
          phase={phase}
          onPhase={setPhase}
          onSignedIn={(t) => {
            token.current = t;
            setNotice(null);
            setPhase("in");
          }}
        />
      </main>
    );
  }

  const signOut = async () => {
    await calls.signOut().catch(() => undefined);
    ended("You have signed out.");
  };

  return <Workspace calls={calls} onSessionEnded={() => ended()} onSignOut={signOut} />;
}

type SignInProps = {
  calls: PublicCalls;
  tenant: string;
  email: string;
  onEmail: (email: string) => void;
  phase: Phase;
  onPhase: (phase: Phase) => void;
  onSignedIn: (token: string) => void;
};

function SignIn({ calls, tenant, email, onEmail, phase, onPhase, onSignedIn }: SignInProps) {
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | undefined>();
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);

  const send = async (e?: FormEvent) => {
    e?.preventDefault();
    const address = email.trim();
    const problem = emailProblem(address);
    if (problem) {
      setError(problem);
      return;
    }
    setBusy(true);
    setError(undefined);
    try {
      await calls.sendCode(tenant, address);
      setCode("");
      setSent(true);
      onPhase("code");
    } catch (err) {
      setError(problemOf(err).message);
    } finally {
      setBusy(false);
    }
  };

  const signIn = async (e: FormEvent) => {
    e.preventDefault();
    if (!/^\d{6}$/.test(code.trim())) {
      setError("Enter the 6-digit code from the email.");
      return;
    }
    setBusy(true);
    setError(undefined);
    try {
      const session = await calls.signIn(tenant, email.trim(), code.trim());
      onSignedIn(session.token);
    } catch (err) {
      const p = problemOf(err);
      setError(p.code === "invalid_code" ? INVALID_CODE_TEXT : p.message);
      setBusy(false);
    }
  };

  if (phase === "email") {
    return (
      <form className="ga-assignee__form" onSubmit={send} noValidate>
        <TextField
          label="Email"
          type="email"
          autoComplete="email"
          value={email}
          maxLength={254}
          error={error}
          hint="The address the action was sent to."
          onChange={(e) => onEmail(e.target.value)}
        />
        <Button type="submit" disabled={busy}>
          Send code
        </Button>
      </form>
    );
  }

  return (
    <form className="ga-assignee__form" onSubmit={signIn} noValidate>
      {sent ? (
        <p role="status">
          If {email.trim()} has actions, a code is on its way. It lasts 10 minutes.
        </p>
      ) : null}
      <TextField
        label="Code"
        inputMode="numeric"
        autoComplete="one-time-code"
        maxLength={6}
        value={code}
        error={error}
        hint="6 digits"
        onChange={(e) => setCode(e.target.value.replace(/\s/g, ""))}
      />
      <div className="ga-assignee__buttons">
        <Button type="submit" disabled={busy}>
          Sign in
        </Button>
        <Button type="button" variant="secondary" disabled={busy} onClick={() => void send()}>
          Send a new code
        </Button>
        <Button
          type="button"
          variant="secondary"
          disabled={busy}
          onClick={() => {
            setError(undefined);
            onPhase("email");
          }}
        >
          Use a different email
        </Button>
      </div>
    </form>
  );
}

type WorkspaceProps = { calls: PublicCalls; onSessionEnded: () => void; onSignOut: () => void };

function Workspace({ calls, onSessionEnded, onSignOut }: WorkspaceProps) {
  const [openId, setOpenId] = useState<string | null>(null);
  const signOut = (
    <Button variant="secondary" onClick={onSignOut}>
      Sign out
    </Button>
  );
  return openId ? (
    <ActionView calls={calls} id={openId} onBack={() => setOpenId(null)} onSessionEnded={onSessionEnded} signOut={signOut} />
  ) : (
    <ActionList calls={calls} onOpen={setOpenId} onSessionEnded={onSessionEnded} signOut={signOut} />
  );
}

type ListProps = {
  calls: PublicCalls;
  onOpen: (id: string) => void;
  onSessionEnded: () => void;
  signOut: ReactNode;
};

function ActionList({ calls, onOpen, onSessionEnded, signOut }: ListProps) {
  const [tab, setTab] = useState<"todo" | "closed">("todo");
  const [items, setItems] = useState<PublicActionOut[] | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const ctrl = new AbortController();
    setItems(null);
    setError(null);
    calls.list(tab, ctrl.signal).then(setItems, (err) => {
      if (isAbort(err)) return;
      const p = problemOf(err);
      if (sessionEnded(p)) onSessionEnded();
      else setError(p);
    });
    return () => ctrl.abort();
  }, [calls, tab, attempt, onSessionEnded]);

  return (
    <main className="ga-assignee">
      <PageHeader title="My actions" description="Actions assigned to your email address." actions={signOut} />
      <Tabs
        label="Action lists"
        idPrefix="ga-assignee"
        tabs={[
          { key: "todo", label: "To do" },
          { key: "closed", label: "Closed" },
        ]}
        value={tab}
        onChange={setTab}
      />
      <div role="tabpanel" id="ga-assignee-panel" aria-labelledby={`ga-assignee-tab-${tab}`}>
        {error ? (
          <ErrorPanel title="Your actions could not be loaded" message={error.message} code={error.code} onRetry={() => setAttempt((n) => n + 1)} />
        ) : !items ? (
          <Spinner label="Loading your actions" />
        ) : items.length === 0 ? (
          <EmptyState title={tab === "todo" ? "Nothing to do" : "No closed actions"} />
        ) : (
          <ul className="ga-assignee__list">
            {items.map((a) => (
              <li key={a.id}>
                <button type="button" className="ga-assignee__item" onClick={() => onOpen(a.id)}>
                  <span className="ga-assignee__number">{a.number}</span>
                  <span className="ga-assignee__title">{a.title}</span>
                  <span className="ga-assignee__meta">
                    {STATUS_LABEL[a.status]}
                    {a.overdue ? ", overdue" : ""}. {a.locationName}. Due {timeText(a.dueAt, a.timeZone)}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </main>
  );
}

type ViewProps = {
  calls: PublicCalls;
  id: string;
  onBack: () => void;
  onSessionEnded: () => void;
  signOut: ReactNode;
};

function ActionView({ calls, id, onBack, onSessionEnded, signOut }: ViewProps) {
  const [action, setAction] = useState<PublicActionOut | null>(null);
  const [evidence, setEvidence] = useState<EvidenceOut[]>([]);
  const [loadError, setLoadError] = useState<ApiProblem | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [values, setValues] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [missing, setMissing] = useState<string[]>([]);
  const [fileErrors, setFileErrors] = useState<string[]>([]);
  const [note, setNote] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [extending, setExtending] = useState(false);
  const missingRef = useRef<HTMLDivElement>(null);

  const failed = useCallback(
    (err: unknown): ApiProblem | null => {
      if (isAbort(err)) return null;
      const p = problemOf(err);
      if (sessionEnded(p)) {
        onSessionEnded();
        return null;
      }
      return p;
    },
    [onSessionEnded],
  );

  useEffect(() => {
    const ctrl = new AbortController();
    setLoadError(null);
    Promise.all([calls.get(id, ctrl.signal), calls.evidence(id, ctrl.signal)]).then(
      ([a, ev]) => {
        setAction(a);
        setEvidence(ev);
        setValues(resolutionValues(a.resolution));
      },
      (err) => {
        const p = failed(err);
        if (p) setLoadError(p);
      },
    );
    return () => ctrl.abort();
  }, [calls, id, attempt, failed]);

  useEffect(() => {
    if (missing.length) missingRef.current?.focus();
  }, [missing]);

  const run = async (work: () => Promise<PublicActionOut>, done: string): Promise<ApiProblem | null> => {
    setBusy(true);
    setProblem(null);
    setNotice(null);
    try {
      const a = await work();
      setAction(a);
      setValues(resolutionValues(a.resolution));
      setNotice(done);
      return null;
    } catch (err) {
      const p = failed(err);
      if (p) setProblem(p.message);
      return p;
    } finally {
      setBusy(false);
    }
  };

  if (loadError) {
    return (
      <main className="ga-assignee">
        <PageHeader title="Action" actions={signOut} />
        <ErrorPanel title="This action could not be loaded" message={loadError.message} code={loadError.code} onRetry={() => setAttempt((n) => n + 1)} />
        <Button variant="secondary" onClick={onBack}>
          Back to my actions
        </Button>
      </main>
    );
  }
  if (!action) {
    return (
      <main className="ga-assignee">
        <Spinner label="Loading the action" />
      </main>
    );
  }

  const working = action.status === "in_progress" || action.status === "rejected";
  const required = new Set(action.resolutionRequirements ?? []);
  const stored = evidence.filter((e) => e.state !== "removed");

  const save = async () => {
    const { body, error } = resolutionBody(values);
    if (error) {
      setProblem(error);
      return;
    }
    await run(() => calls.saveResolution(action.id, body), "Resolution saved.");
  };

  const submit = async () => {
    setMissing([]);
    const p = await run(() => calls.submit(action.id), `${action.number} was sent for review.`);
    const details = p?.details as { missing?: string[] } | undefined;
    if (p?.code === "missing_items" && details?.missing) {
      setProblem(null);
      setMissing(details.missing);
    }
  };

  const addNote = async () => {
    const text = note.trim();
    if (!text) {
      setProblem("Write the note first.");
      return;
    }
    setBusy(true);
    setProblem(null);
    try {
      const created = await calls.addNote(action.id, text);
      setEvidence((list) => [...list, created.evidence]);
      setNote("");
    } catch (err) {
      const p = failed(err);
      if (p) setProblem(p.message);
    } finally {
      setBusy(false);
    }
  };

  const addFiles = async (files: FileList | null) => {
    if (!files?.length) return;
    const errors: string[] = [];
    let count = stored.length;
    setBusy(true);
    for (const file of Array.from(files)) {
      const why = fileProblem(file, count);
      if (why) {
        errors.push(why);
        continue;
      }
      try {
        const added = await uploadEvidence({ ...calls.upload(action.id), post: postForm }, file);
        count += 1;
        setEvidence((list) => [...list, added]);
      } catch (err) {
        if (!(err instanceof ApiFailure)) {
          errors.push(err instanceof Error ? err.message : `${file.name} could not be added.`);
          continue;
        }
        const p = failed(err);
        if (!p) {
          setBusy(false);
          return;
        }
        errors.push(`${file.name}: ${p.message}`);
      }
    }
    setFileErrors(errors);
    setBusy(false);
  };

  const removeEvidence = async (e: EvidenceOut) => {
    setBusy(true);
    try {
      const removed = await calls.upload(action.id).remove(e.id);
      setEvidence((list) => list.map((x) => (x.id === e.id ? removed : x)));
    } catch (err) {
      const p = failed(err);
      if (p) setProblem(p.message);
    } finally {
      setBusy(false);
    }
  };

  const openEvidence = async (e: EvidenceOut) => {
    try {
      const { url } = await calls.link(e.id);
      window.open(url, "_blank", "noopener");
    } catch (err) {
      const p = failed(err);
      if (p) setProblem(p.message);
    }
  };

  return (
    <main className="ga-assignee">
      <PageHeader title={action.title} description={`${action.number}. ${action.companyName}, ${action.locationName}`} actions={signOut} />
      <Button variant="secondary" onClick={onBack}>
        Back to my actions
      </Button>

      <dl className="ga-assignee__facts">
        <dt>Status</dt>
        <dd>{STATUS_LABEL[action.status]}</dd>
        <dt>Due</dt>
        <dd>
          {timeText(action.dueAt, action.timeZone)}
          {action.overdue ? " (overdue)" : ""}
        </dd>
        {action.priority ? (
          <>
            <dt>Priority</dt>
            <dd>{action.priority.label}</dd>
          </>
        ) : null}
        {action.checklistName ? (
          <>
            <dt>Checklist</dt>
            <dd>{action.checklistName}</dd>
          </>
        ) : null}
        {action.questionText ? (
          <>
            <dt>Question</dt>
            <dd>{action.questionText}</dd>
          </>
        ) : null}
      </dl>
      {action.description ? <p className="ga-assignee__description">{action.description}</p> : null}
      {action.status === "rejected" && action.rejectedReason ? (
        <p className="ga-assignee__rejected">Sent back by the reviewer: {action.rejectedReason}</p>
      ) : null}

      {notice ? (
        <p className="ga-assignee__notice" role="status">
          {notice}
        </p>
      ) : null}
      {problem ? (
        <p className="ga-assignee__problem" role="alert">
          {problem}
        </p>
      ) : null}
      {missing.length ? (
        <div className="ga-actions-missing" role="alert" tabIndex={-1} ref={missingRef}>
          Add before submitting: {missing.map((m) => MISSING_NAMES[m] ?? m).join(", ")}.
        </div>
      ) : null}

      <div className="ga-assignee__buttons">
        {action.status === "open" ? (
          <Button disabled={busy} onClick={() => void run(() => calls.start(action.id), "Work started.")}>
            Start work
          </Button>
        ) : null}
        {working ? (
          <Button disabled={busy} onClick={() => void submit()}>
            Submit for review
          </Button>
        ) : null}
        {action.mayRequestExtension && action.status !== "submitted" && action.status !== "closed" ? (
          <Button variant="secondary" disabled={busy} onClick={() => setExtending(true)}>
            Request more time
          </Button>
        ) : null}
      </div>

      {working ? (
        <section className="ga-assignee__section" aria-labelledby="ga-assignee-resolution">
          <h2 id="ga-assignee-resolution">Resolution</h2>
          {RESOLUTION_FIELDS.map((f) =>
            f.key === "estimated_cost" ? (
              <TextField
                key={f.key}
                label={f.label}
                inputMode="decimal"
                hint={required.has(f.key) ? "Needed before you submit." : "Optional."}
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
                rows={3}
                maxLength={4000}
                hint={required.has(f.key) ? "Needed before you submit." : "Optional."}
                value={values[f.key] ?? ""}
                onChange={(e) => {
                  const typed = e.target.value;
                  setValues((v) => ({ ...v, [f.key]: typed }));
                }}
              />
            ),
          )}
          <Button variant="secondary" disabled={busy} onClick={() => void save()}>
            Save resolution
          </Button>
        </section>
      ) : null}

      <section className="ga-assignee__section" aria-labelledby="ga-assignee-evidence">
        <h2 id="ga-assignee-evidence">Evidence</h2>
        {stored.length === 0 ? (
          <p>No evidence yet.</p>
        ) : (
          <ul className="ga-assignee__evidence">
            {stored.map((e) => (
              <li key={e.id}>
                <span>{e.kind === "note" ? e.note : e.fileName}</span>
                {e.kind !== "note" && e.state === "stored" ? (
                  <Button variant="secondary" onClick={() => void openEvidence(e)}>
                    Open {e.fileName}
                  </Button>
                ) : null}
                {working ? (
                  <Button variant="secondary" disabled={busy} onClick={() => void removeEvidence(e)}>
                    Remove {e.kind === "note" ? "note" : e.fileName}
                  </Button>
                ) : null}
              </li>
            ))}
          </ul>
        )}
        {fileErrors.length ? (
          <ul className="ga-assignee__problem">
            {fileErrors.map((m) => (
              <li key={m}>{m}</li>
            ))}
          </ul>
        ) : null}
        {working || action.status === "open" ? (
          <>
            <TextArea label="Note" rows={2} maxLength={4000} value={note} onChange={(e) => setNote(e.target.value)} />
            <Button variant="secondary" disabled={busy} onClick={() => void addNote()}>
              Add note
            </Button>
            <div className="ga-assignee__files">
              <label>
                Add photos
                <input
                  type="file"
                  accept={PHOTO_ACCEPT}
                  multiple
                  disabled={busy}
                  onChange={(e) => {
                    void addFiles(e.target.files);
                    e.target.value = "";
                  }}
                />
              </label>
              <label>
                Add PDF files
                <input
                  type="file"
                  accept={FILE_ACCEPT}
                  multiple
                  disabled={busy}
                  onChange={(e) => {
                    void addFiles(e.target.files);
                    e.target.value = "";
                  }}
                />
              </label>
            </div>
          </>
        ) : null}
      </section>

      <ExtensionDialog
        open={extending}
        action={action}
        calls={calls}
        onClose={() => setExtending(false)}
        onSent={() => {
          setExtending(false);
          setNotice("Your request was sent to the reviewer. The due date changes only if they agree.");
        }}
        onFailed={failed}
      />
    </main>
  );
}

type ExtensionProps = {
  open: boolean;
  action: PublicActionOut;
  calls: PublicCalls;
  onClose: () => void;
  onSent: () => void;
  onFailed: (err: unknown) => ApiProblem | null;
};

function ExtensionDialog({ open, action, calls, onClose, onSent, onFailed }: ExtensionProps) {
  const [when, setWhen] = useState("");
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | undefined>();
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (open) {
      setWhen("");
      setReason("");
      setError(undefined);
    }
  }, [open]);

  const send = async () => {
    const at = fromZoneInput(when, action.timeZone);
    if (!at) {
      setError("Choose the new due date and time.");
      return;
    }
    if (reason.trim().length < 3) {
      setError("Write a reason of at least 3 characters.");
      return;
    }
    setBusy(true);
    setError(undefined);
    try {
      await calls.requestExtension(action.id, at, reason.trim());
      onSent();
    } catch (err) {
      const p = onFailed(err);
      if (p) setError(p.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog
      open={open}
      title="Request more time"
      onClose={onClose}
      dismissDisabled={busy}
      size="sm"
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button onClick={() => void send()} disabled={busy}>
            Send request
          </Button>
        </>
      }
    >
      {error ? <p className="ga-assignee__problem">{error}</p> : null}
      <TextField
        label="New due date"
        type="datetime-local"
        hint={`Time in ${action.timeZone}.`}
        value={when}
        onChange={(e) => setWhen(e.target.value)}
      />
      <TextArea label="Reason" rows={3} maxLength={1000} value={reason} onChange={(e) => setReason(e.target.value)} />
    </Dialog>
  );
}
