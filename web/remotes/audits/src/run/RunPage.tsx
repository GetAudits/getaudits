import { useCan, useHost } from "@getaudits/host-contract";
import { AuditStrip, Button, ConfirmDialog, ErrorPanel, formatDate, NARROW_QUERY, Score, PageHeader, SearchBox, Spinner, useMediaQuery, useToast } from "@getaudits/ui-kit";
import { marks, problems as submitProblems, visibleQuestions, type Problem } from "@getaudits/checklist";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router";
import { GroupAndPerson } from "../shared/GroupAndPerson";
import { QuestionActions, useAuditActions } from "../actions/auditActions";
import { useAuditsClient } from "../api/client";
import { ApiFailure, isAbort, problemOf, unwrap, type ApiProblem } from "../api/errors";
import {
  questionPictureApiAuditsAuditsAuditIdQuestionsQuestionIdPictureGet,
  addAttachmentApiAuditsAuditsAuditIdAttachmentsPost,
  cancelApiAuditsAuditsAuditIdCancelPost,
  submitApiAuditsAuditsAuditIdSubmitPost,
  attachmentLinkApiAuditsAttachmentsAttachmentIdLinkGet,
  completeAttachmentApiAuditsAttachmentsAttachmentIdCompletePost,
  getAuditApiAuditsAuditsAuditIdGet,
  removeAttachmentApiAuditsAttachmentsAttachmentIdRemovePost,
  saveAnswersApiAuditsAuditsAuditIdAnswersPut,
} from "../api/generated/audits/sdk.gen";
import type { AuditOut } from "../api/generated/audits/types.gen";
import { ACTIONS } from "../features";
import { RATING_LABEL } from "../list/auditsApi";
import { PROBLEM_TEXT, pageOf, questionText } from "../view/viewModel";
import { ViewPage } from "../view/ViewPage";
import { RunBar } from "./RunBar";
import { SaveQueue, type Change, type PendingStore, type QueueState } from "./queue";
import { QuestionField } from "./QuestionField";
import { QuestionPicture } from "./QuestionPicture";
import {
  contentOf,
  entriesOf,
  nextOpen,
  openOnPage,
  pageTitle,
  progress,
  runningScore,
  searchSections,
  sectionTitle,
  valuesOf,
  type Entries,
  type RunBox,
} from "./runModel";
import { Attachments } from "./attachments/Attachments";
import { OFFLINE, postForm, type UploadDeps } from "./attachments/uploader";
import { drawStamp, governanceOf, positionFor, sharedPosition, stampLines } from "../shared/governance";
import { useAttachments } from "./attachments/useAttachments";
import { deviceStores, type FileStore } from "./store";

const STATUS_TEXT: Record<QueueState["status"], string> = {
  saved: "All changes saved",
  saving: "Saving",
  waiting: "Saving",
  offline: "Offline: changes kept on this device",
  error: "Could not save. Trying again.",
  conflict: "This audit changed elsewhere",
};

export type RunPageProps = {
  root: string;
  /** Where waiting changes are kept; IndexedDB unless a test passes one. */
  store?: PendingStore;
  /** Where files wait to upload; IndexedDB unless a test passes one. */
  files?: FileStore;
  /** Posts an upload form to the file store; the browser's fetch unless a test passes one. */
  post?: UploadDeps["post"];
  /** Queue timing, for tests. */
  debounceMs?: number;
};

function applyChange(entries: Entries, c: Change): Entries {
  const prev = entries[c.questionId] ?? {};
  const next = { ...prev };
  if (c.clear) next.value = null;
  else if ("value" in c) next.value = c.value;
  if (c.note !== undefined) next.note = c.note || null;
  return { ...entries, [c.questionId]: next };
}

/** Run an in-progress audit: answer, note, save as you go, work offline (005 T13, T14). */
/** Runs an SDK call for an attachment, marking a lost connection so the file waits. */
async function call<T>(promise: Parameters<typeof unwrap<T>>[0]): Promise<T> {
  try {
    return await unwrap(promise);
  } catch (err) {
    const p = problemOf(err);
    if (err instanceof ApiFailure && p.status === 0) throw OFFLINE;
    throw { kind: "refused", message: p.message };
  }
}

export function RunPage({ root, store, files, post = postForm, debounceMs }: RunPageProps) {
  const { auditId = "" } = useParams();
  const client = useAuditsClient();
  const [audit, setAudit] = useState<AuditOut | null>(null);
  const [entries, setEntries] = useState<Entries>({});
  const [loadError, setLoadError] = useState<ApiProblem | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [queueState, setQueueState] = useState<QueueState | null>(null);
  const [durable, setDurable] = useState(true);
  const [pageIndex, setPageIndex] = useState(0);
  const [search, setSearch] = useState("");
  const phone = useMediaQuery(NARROW_QUERY);
  const [submitIssues, setSubmitIssues] = useState<{ problems: Problem[]; message: string | null } | null>(null);
  const [submitting, setSubmitting] = useState(false);
  // The seal shows once, right after this person's submit (014 T12).
  const [sealed, setSealed] = useState(false);
  const [cancelling, setCancelling] = useState<"ask" | "busy" | null>(null);
  const [current, setCurrent] = useState<string | null>(null);
  const [focusQuestion, setFocusQuestion] = useState<string | null>(null);
  const issuesRef = useRef<HTMLDivElement | null>(null);
  const session = useHost().session;
  const canArchive = useCan(ACTIONS.archive);
  const queueRef = useRef<SaveQueue | null>(null);
  const [stores, setStores] = useState<{ changes: PendingStore; files: FileStore } | null>(
    store && files ? { changes: store, files } : null,
  );
  const toast = useToast();
  const waitingFiles = useRef(0);

  useEffect(() => {
    if (store && files) return;
    let live = true;
    void deviceStores().then((s) => {
      if (!live) return;
      setDurable(s.durable);
      setStores({ changes: store ?? s.changes, files: files ?? s.files });
    });
    return () => {
      live = false;
    };
  }, [store, files]);

  const uploadDeps = useMemo(
    () => ({
      add: (id: string, body: Parameters<UploadDeps["add"]>[1]) =>
        call(addAttachmentApiAuditsAuditsAuditIdAttachmentsPost({ client, path: { audit_id: id }, body })),
      post,
      complete: (id: string) => call(completeAttachmentApiAuditsAttachmentsAttachmentIdCompletePost({ client, path: { attachment_id: id } })),
      remove: (id: string) => call(removeAttachmentApiAuditsAttachmentsAttachmentIdRemovePost({ client, path: { attachment_id: id } })),
      link: async (id: string, original = false) =>
        (await call(attachmentLinkApiAuditsAttachmentsAttachmentIdLinkGet({ client, path: { attachment_id: id }, ...(original ? { query: { original: true } } : {}) }))).url,
    }),
    [client, post],
  );
  const initialAttachments = useMemo(() => audit?.attachments ?? [], [audit]);
  const governance = governanceOf(session);
  // 009 T15 (FR-009-19): photos carry the date, time and place drawn in, with the original kept.
  const stampPosition = useMemo(() => sharedPosition(), []);
  const stamp = useMemo(
    () =>
      governance.stampPhotos
        ? async (photo: Blob) => drawStamp(photo, stampLines(new Date(), governance.dateFormat, await stampPosition()))
        : undefined,
    [governance.stampPhotos, governance.dateFormat, stampPosition],
  );
  const attachments = useAttachments(
    auditId,
    initialAttachments,
    audit?.status === "in_progress" ? (stores?.files ?? null) : null,
    uploadDeps,
    (message) => toast.show({ message, tone: "error" }),
    stamp,
  );
  waitingFiles.current = attachments.waiting.length;

  useEffect(() => {
    const abort = new AbortController();
    setLoadError(null);
    setAudit(null);
    unwrap(getAuditApiAuditsAuditsAuditIdGet({ client, signal: abort.signal, path: { audit_id: auditId } })).then(
      (a) => {
        setAudit(a);
        setEntries(entriesOf(a));
      },
      (err) => {
        if (!isAbort(err)) setLoadError(problemOf(err));
      },
    );
    return () => abort.abort();
  }, [client, auditId, reloadKey]);

  const send = useCallback(
    async (baseRevision: number, changes: Change[]) => {
      try {
        const out = await unwrap(
          saveAnswersApiAuditsAuditsAuditIdAnswersPut({
            client,
            path: { audit_id: auditId },
            body: {
              baseRevision,
              changes: changes.map((c) => ({
                questionId: c.questionId,
                ...("value" in c && !c.clear ? { value: c.value } : {}),
                ...(c.clear ? { clear: true } : {}),
                ...(c.note !== undefined ? { note: c.note } : {}),
              })),
            },
          }),
        );
        return { revision: out.revision };
      } catch (err) {
        const p = problemOf(err);
        if (err instanceof ApiFailure && p.status === 0) throw { kind: "offline" };
        if (p.code === "stale_revision") {
          const revision = (p.details as { revision?: number } | undefined)?.revision ?? baseRevision;
          throw { kind: "stale", revision };
        }
        throw { kind: "error", message: p.message };
      }
    },
    [client, auditId],
  );

  // One queue per loaded audit revision; a reload starts a fresh one.
  useEffect(() => {
    if (!audit || audit.status !== "in_progress" || !stores) return;
    let queue: SaveQueue | null = null;
    let unsubscribe = () => {};
    let cancelled = false;
    (async () => {
      queue = new SaveQueue(audit.id, audit.revision, send, stores.changes, debounceMs === undefined ? {} : { debounceMs });
      queueRef.current = queue;
      unsubscribe = queue.subscribe(setQueueState);
      setQueueState(queue.current);
      const kept = await queue.restore();
      if (!cancelled && kept.length) setEntries((e) => kept.reduce(applyChange, e));
    })();
    return () => {
      cancelled = true;
      unsubscribe();
      queue?.dispose();
      queueRef.current = null;
    };
  }, [audit, send, stores, debounceMs]);

  useEffect(() => {
    const online = () => queueRef.current?.flush();
    const leave = (e: BeforeUnloadEvent) => {
      if (queueRef.current?.current.waiting || waitingFiles.current) {
        e.preventDefault();
        e.returnValue = "";
      }
    };
    window.addEventListener("online", online);
    window.addEventListener("beforeunload", leave);
    return () => {
      window.removeEventListener("online", online);
      window.removeEventListener("beforeunload", leave);
    };
  }, []);

  const content = useMemo(() => (audit ? contentOf(audit) : null), [audit]);

  useEffect(() => {
    if (!focusQuestion) return;
    document.getElementById(`question-${focusQuestion}`)?.focus();
    setFocusQuestion(null);
  }, [focusQuestion, pageIndex]);

  useEffect(() => {
    if (submitIssues) issuesRef.current?.focus();
  }, [submitIssues]);
  const shown = useMemo(
    () => new Set(content ? visibleQuestions(content, valuesOf(entries)).map((q) => q.id) : []),
    [content, entries],
  );
  // The view page loads its own; here only while the audit is being answered (006 T17).
  const auditActions = useAuditActions(audit && audit.status === "in_progress" && !audit.archived ? audit : null);

  // One stable loader per question, so a picture's short-lived link is read once per showing.
  // Above every early return, so the hooks keep their order when a failed load is retried.
  const pictureLoaders = useMemo(() => new Map<string, () => Promise<string>>(), [client, auditId]);
  const pictureOf = (questionId: string) => {
    let load = pictureLoaders.get(questionId);
    if (!load) {
      load = () =>
        unwrap(
          questionPictureApiAuditsAuditsAuditIdQuestionsQuestionIdPictureGet({
            client,
            path: { audit_id: auditId, question_id: questionId },
          }),
        ).then((link) => link.url);
      pictureLoaders.set(questionId, load);
    }
    return load;
  };

  if (loadError) {
    return (
      <ErrorPanel
        title="Could not load this audit"
        message={loadError.message}
        onRetry={loadError.status === 404 ? undefined : () => setReloadKey((k) => k + 1)}
      />
    );
  }
  if (!audit || !content) return <Spinner label="Loading audit" />;
  const shownAudit = (out: AuditOut, justSubmitted = false) => {
    setSealed(justSubmitted);
    setAudit(out);
    setEntries(entriesOf(out));
    setPageIndex(0);
    setSubmitIssues(null);
  };
  if (audit.status !== "in_progress" || audit.archived) {
    return <ViewPage audit={audit} root={root} attachments={attachments} onChanged={(out) => shownAudit(out)} sealed={sealed} />;
  }

  const submit = async () => {
    const notes: Record<string, string | null | undefined> = {};
    for (const [id, e] of Object.entries(entries)) notes[id] = e.note;
    const photos: Record<string, number> = {};
    const pending: Record<string, number> = {};
    for (const a of attachments.stored) if (a.kind === "photo") photos[a.questionId] = (photos[a.questionId] ?? 0) + 1;
    for (const w of attachments.waiting) {
      pending[w.questionId] = (pending[w.questionId] ?? 0) + 1;
      if (w.kind === "photo") photos[w.questionId] = (photos[w.questionId] ?? 0) + 1;
    }
    const local = submitProblems(content, valuesOf(entries), { notes, photos, pending });
    if (local.length) return setSubmitIssues({ problems: local, message: null });
    setSubmitting(true);
    try {
      const state = await (queueRef.current?.settle() ?? Promise.resolve(null));
      if (state && state.status !== "saved") {
        return setSubmitIssues({ problems: [], message: "Your latest answers are not saved yet. Submit once they are saved." });
      }
      const position = await positionFor(governance.captureAtCompletion);
      const out = await unwrap(
        submitApiAuditsAuditsAuditIdSubmitPost({ client, path: { audit_id: audit.id }, ...(position ? { body: { position } } : {}) }),
      );
      shownAudit(out, true);
    } catch (err) {
      const p = problemOf(err);
      const found = (p.details as { problems?: Problem[] } | undefined)?.problems;
      setSubmitIssues(p.code === "incomplete" && Array.isArray(found) ? { problems: found, message: null } : { problems: [], message: p.message });
    } finally {
      setSubmitting(false);
    }
  };

  const goTo = (questionId: string) => {
    const index = pageOf(content, questionId);
    if (index >= 0) setPageIndex(index);
    setSearch("");
    setFocusQuestion(questionId);
  };

  const mayCancel = canArchive || audit.auditorId === session?.userId;

  const readOnly = queueState?.status === "conflict";
  const change = (c: Change) => {
    if (readOnly) return;
    setEntries((e) => applyChange(e, c));
    queueRef.current?.add(c);
  };

  const done = progress(content, entries);
  const live = content.scoring ? runningScore(content, entries) : null;
  const open = openOnPage(content, entries);
  const found = searchSections(content, search);
  const page = content.pages[pageIndex] ?? content.pages[0];
  const visibleSections = new Set(found.find((f) => f.pageIndex === pageIndex)?.sectionIds ?? []);

  const renderBox = (box: RunBox, level: 2 | 3) => {
    const questions = (box.questions ?? []).filter((q) => shown.has(q.id));
    const Heading = level === 2 ? "h2" : "h3";
    return (
      <section key={box.id} className="ga-audits-run__section" aria-label={sectionTitle(box)}>
        <Heading>{sectionTitle(box)}</Heading>
        {box.help ? <p className="ga-audits-question__hint">{box.help}</p> : null}
        {questions.map((q) => (
          <QuestionField
            key={q.id}
            question={q}
            entry={entries[q.id]}
            photos={attachments.photosFor(q.id)}
            anchorId={`question-${q.id}`}
            picture={q.picture ? <QuestionPicture alt={q.text || "Reference picture"} load={pictureOf(q.id)} /> : undefined}
            readOnly={readOnly}
            onValue={(value) => change(value === null ? { questionId: q.id, clear: true } : { questionId: q.id, value })}
            onNote={(note) => change({ questionId: q.id, note })}
            attachments={
              <>
                <Attachments questionId={q.id} label={q.text?.trim() || "Untitled question"} api={attachments} readOnly={readOnly} />
                <QuestionActions ctl={auditActions} question={{ id: q.id, text: q.text?.trim() || "Untitled question" }} nested />
              </>
            }
          />
        ))}
      </section>
    );
  };

  // The strip shows which question has the focus.
  const noteQuestion = (target: Element) => {
    const id = target.closest('[id^="question-"]')?.id.slice("question-".length);
    if (id && shown.has(id)) setCurrent(id);
  };

  const status = queueState?.status ?? "saved";
  return (
    <div className="ga-audits-run" data-focus-mode onFocus={(e) => noteQuestion(e.target)}>
      <PageHeader
        title={`${audit.checklistName} (version ${audit.versionNumber})`}
        description={`${audit.reportNo} · ${audit.location.name} · ${formatDate(audit.auditDate)} · ${audit.auditorName}`}
        actions={<Link data-back to={root}>Back to audits</Link>}
      />
      <GroupAndPerson root={root} audit={audit} />
      {auditActions.notice}
      <div className="ga-audits-run__summary">
        {live ? (
          <Score
            plain
            value={live.percentage}
            detail={live.percentage === null ? `${live.score} of ${live.max}` : `${live.score} of ${live.max}, ${RATING_LABEL[live.rating]}`}
          />
        ) : null}
        <p>
          <strong>Progress:</strong> {`${done.answered} of ${done.required} required answered`}
        </p>
        <p role="status" aria-live="polite" className={`ga-audits-save ga-audits-save--${status}`}>
          {STATUS_TEXT[status]}
          {queueState?.waiting && status !== "saving" ? ` (${queueState.waiting} waiting)` : ""}
        </p>
        {!durable ? <p className="ga-audits-question__need">This browser cannot keep changes offline. Stay connected until saved.</p> : null}
        <div className="ga-audits-run__strip">
          <AuditStrip size="lg" marks={marks(content, valuesOf(entries))} current={current === null ? null : [...shown].indexOf(current)} />
        </div>
      </div>
      {readOnly ? (
        <div className="ga-audits-run__conflict" role="alert">
          <p>Someone else saved this audit since you opened it. Your unsaved changes are kept on this device but were not sent.</p>
          <Button
            onClick={async () => {
              await queueRef.current?.discard();
              setReloadKey((k) => k + 1);
            }}
          >
            Reload latest answers
          </Button>
        </div>
      ) : null}
      {phone ? (
        <RunBar
          {...done}
          next={nextOpen(content, entries, current)}
          onNext={goTo}
          onSubmit={() => void submit()}
          submitting={submitting}
          disabled={readOnly}
        />
      ) : null}
      <div className="ga-audits-run__layout">
        <nav aria-label="Pages" className="ga-audits-run__pages" data-single={content.pages.length === 1} data-short={(content.pages[0]?.sections?.length ?? 0) <= 3}>
          <SearchBox label="Search sections" showLabel onSearch={setSearch} debounceMs={200} />
          <ul>
            {content.pages.map((p, i) => {
              const hit = found.some((f) => f.pageIndex === i);
              if (!hit) return null;
              return (
                <li key={p.id}>
                  <button type="button" aria-current={i === pageIndex ? "page" : undefined} onClick={() => setPageIndex(i)}>
                    {pageTitle(p, i)}
                    {open[i] ? ` (${open[i]} open)` : ""}
                  </button>
                </li>
              );
            })}
          </ul>
          {found.length === 0 ? <p>No sections match.</p> : null}
        </nav>
        <div className="ga-audits-run__page">
          <h2 className="ga-audits-run__page-title">{page ? pageTitle(page, content.pages.indexOf(page)) : ""}</h2>
          {(page?.sections ?? [])
            .filter((s) => !search.trim() || visibleSections.has(s.id))
            .map((s) => (
              <div key={s.id}>
                {renderBox(s, 2)}
                {(s.subsections ?? []).map((b) => renderBox(b, 3))}
              </div>
            ))}
          <div className="ga-audits-run__pager">
            {pageIndex > 0 ? <Button onClick={() => setPageIndex(pageIndex - 1)}>Previous page</Button> : null}
            {pageIndex < content.pages.length - 1 ? <Button onClick={() => setPageIndex(pageIndex + 1)}>Next page</Button> : null}
          </div>
          {submitIssues ? (
            <div ref={issuesRef} tabIndex={-1} role="alert" className="ga-audits-run__issues">
              <h2>Before you submit</h2>
              {submitIssues.message ? <p>{submitIssues.message}</p> : null}
              {submitIssues.problems.length ? (
                <ul>
                  {submitIssues.problems.map((p) => (
                    <li key={`${p.questionId}-${p.code}`}>
                      <button type="button" className="ga-audits-link" onClick={() => goTo(p.questionId)}>
                        {`${questionText(content, p.questionId)}: ${PROBLEM_TEXT[p.code] ?? p.code}`}
                      </button>
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
          ) : null}
          <div className="ga-audits-run__finish">
            {phone ? null : (
              <Button variant="primary" loading={submitting} disabled={readOnly} onClick={() => void submit()}>
                Submit audit
              </Button>
            )}
            {mayCancel ? (
              <Button variant="secondary" disabled={readOnly} onClick={() => setCancelling("ask")}>
                Cancel audit
              </Button>
            ) : null}
          </div>
          <ConfirmDialog
            open={cancelling !== null}
            title="Cancel audit"
            message="The audit is archived with the reason cancelled. Its answers are kept and an administrator can restore it."
            confirmLabel="Cancel audit"
            cancelLabel="Keep working"
            tone="danger"
            busy={cancelling === "busy"}
            onCancel={() => setCancelling(null)}
            onConfirm={async () => {
              setCancelling("busy");
              try {
                await queueRef.current?.settle();
                const out = await unwrap(cancelApiAuditsAuditsAuditIdCancelPost({ client, path: { audit_id: audit.id } }));
                toast.show({ message: "Audit cancelled", tone: "success" });
                shownAudit(out);
              } catch (err) {
                toast.show({ message: problemOf(err).message, tone: "error" });
              } finally {
                setCancelling(null);
              }
            }}
          />
        </div>
      </div>
      {auditActions.dialog}
    </div>
  );
}

