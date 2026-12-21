import { useHost } from "@getaudits/host-contract";
import { Button, ConfirmDialog, ErrorPanel, Spinner, TextArea, useToast } from "@getaudits/ui-kit";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { useCopilotClient } from "../api/client";
import { isAbort, problemOf, unwrap } from "../api/errors";
import {
  convertApiCopilotConversionsConversionIdDraftPost,
  deleteConversationApiCopilotConversationsConversationIdDelete,
  getConversationApiCopilotConversationsConversationIdGet,
  listConversationsApiCopilotConversationsGet,
  startConversionApiCopilotConversionsPost,
} from "../api/generated/copilot/sdk.gen";
import type { ChatDraft, ConversationOut, MessageOut } from "../api/generated/copilot/types.gen";
import { ACCEPT, convertFiles, filesProblem, FILES_RULE, postForm } from "./convert";
import { Message, type Turn } from "./Message";
import { ask, type ChatEvent } from "./stream";
import { useDraftOpener } from "./useDraftOpener";

export const LABEL = "AI draft. Check it before you rely on it.";
export const SUGGESTIONS = [
  "Generate a fire safety inspection template",
  "Which locations scored lowest this month?",
  "What are the most failed questions this quarter?",
  "Which actions are overdue?",
];
const MAX_TEXT = 2000;
const READING: Record<string, string> = { draft_checklist: "Drafting a checklist" };

function turnOf(m: MessageOut): Turn {
  return {
    id: m.id,
    role: m.role,
    text: m.text,
    status: m.status,
    figures: m.figures,
    figuresNote: m.figuresNote ?? null,
    drafts: m.drafts,
    label: m.label ?? null,
  };
}

type Pending = { text: string; reading: string | null };

/**
 * The Copilot page (FR-010-10 to 13): suggestions, a message box, answers streamed into a live
 * region a sentence at a time, the figures each answer used, draft cards, Attach file, and the
 * person's own conversations, newest first, with New conversation and Delete.
 */
export function CopilotPage({ root, conversationId }: { root: string; conversationId?: string }) {
  const { apiClient } = useHost();
  const client = useCopilotClient();
  const navigate = useNavigate();
  const toast = useToast();
  const drafts = useDraftOpener();

  const [conversations, setConversations] = useState<ConversationOut[]>([]);
  const [listFailed, setListFailed] = useState(false);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [pending, setPending] = useState<Pending | null>(null);
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [step, setStep] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<ConversationOut | null>(null);
  const [busyDelete, setBusyDelete] = useState(false);
  const [attempt, setAttempt] = useState(0);
  // The conversation on screen; a new one gets its id from the stream, before the URL changes.
  const shown = useRef<string | undefined>(undefined);
  const stop = useRef<AbortController | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  const loadList = useCallback(() => {
    unwrap(listConversationsApiCopilotConversationsGet({ client, query: { limit: 50 } })).then(
      (page) => {
        setConversations(page.items);
        setListFailed(false);
      },
      (err) => {
        if (!isAbort(err)) setListFailed(true);
      },
    );
  }, [client]);

  useEffect(loadList, [loadList]);

  useEffect(() => {
    if (conversationId === shown.current) return;
    shown.current = conversationId;
    stop.current?.abort();
    setPending(null);
    setError(null);
    setLoadError(null);
    if (!conversationId) {
      setTurns([]);
      return;
    }
    const ctrl = new AbortController();
    setLoading(true);
    unwrap(getConversationApiCopilotConversationsConversationIdGet({ client, path: { conversation_id: conversationId }, signal: ctrl.signal }))
      .then((c) => setTurns(c.messages.map(turnOf)))
      .catch((err) => {
        if (!isAbort(err)) setLoadError(problemOf(err).message);
      })
      .finally(() => setLoading(false));
    return () => ctrl.abort();
  }, [client, conversationId, attempt]);

  useEffect(() => () => stop.current?.abort(), []);

  const busy = pending !== null || step !== null;

  async function send(question: string) {
    const q = question.trim();
    if (!q || busy) return;
    setError(null);
    const asked: Turn = { id: `asked-${Date.now()}`, role: "user", text: q };
    setTurns((t) => [...t, asked]);
    setText("");
    setPending({ text: "", reading: null });
    const ctrl = new AbortController();
    stop.current = ctrl;
    const onEvent = (event: ChatEvent) => {
      switch (event.type) {
        case "start":
          if (shown.current !== event.conversationId) {
            shown.current = event.conversationId;
            navigate(`${root}c/${event.conversationId}`, { replace: !conversationId });
          }
          break;
        case "text":
          setPending((p) => (p ? { text: p.text + event.text, reading: null } : p));
          break;
        case "tool":
          setPending((p) => (p ? { ...p, reading: READING[event.name] ?? "Reading figures" } : p));
          break;
        case "reset":
          setPending((p) => (p ? { ...p, text: "" } : p));
          break;
        case "done":
          setPending(null);
          setTurns((t) => [...t, { id: event.messageId, role: "assistant", ...event }]);
          break;
        case "error":
          setPending(null);
          setError(event.message);
          break;
      }
    };
    try {
      await ask(apiClient, { text: q, conversationId: shown.current }, onEvent, ctrl.signal);
    } catch (err) {
      if (isAbort(err)) return;
      // Refused before it was asked (AI off, allowance used, too many requests): nothing saved.
      setTurns((t) => t.filter((x) => x !== asked));
      setText(q);
      setError(problemOf(err).message);
    } finally {
      setPending(null);
      if (stop.current === ctrl) stop.current = null;
      loadList();
    }
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    void send(text);
  }

  async function attach(files: File[]) {
    const problem = filesProblem(files);
    if (problem) {
      setError(problem);
      return;
    }
    setError(null);
    try {
      const draft = await convertFiles(
        {
          start: (list) => unwrap(startConversionApiCopilotConversionsPost({ client, body: { files: list } })),
          post: postForm,
          convert: (id) =>
            unwrap(convertApiCopilotConversionsConversionIdDraftPost({ client, path: { conversion_id: id }, body: { scoring: "pass_fail" } })),
        },
        files,
        setStep,
      );
      drafts.open({ ...draft, label: draft.label ?? LABEL });
    } catch (err) {
      setError(err instanceof Error && !("problem" in err) ? err.message : problemOf(err).message);
    } finally {
      setStep(null);
    }
  }

  async function remove(c: ConversationOut) {
    setBusyDelete(true);
    try {
      await unwrap(deleteConversationApiCopilotConversationsConversationIdDelete({ client, path: { conversation_id: c.id } }));
      setConversations((list) => list.filter((x) => x.id !== c.id));
      toast.show({ message: "Conversation deleted", tone: "success" });
      if (c.id === shown.current) navigate(root);
    } catch (err) {
      toast.show({ message: problemOf(err).message, tone: "error" });
    } finally {
      setBusyDelete(false);
      setDeleting(null);
    }
  }

  const openDraft = (d: ChatDraft) => drafts.open({ ...d, label: LABEL });
  const empty = turns.length === 0 && !pending && !loading && !loadError;

  return (
    <div className="ga-copilot">
      <nav className="ga-copilot-history" aria-label="Conversations">
        <Button variant="secondary" onClick={() => navigate(root)} disabled={busy}>
          New conversation
        </Button>
        {listFailed ? <p className="ga-copilot-muted">Conversations could not be loaded.</p> : null}
        {conversations.length === 0 && !listFailed ? <p className="ga-copilot-muted">No conversations yet.</p> : null}
        <ul>
          {conversations.map((c) => (
            <li key={c.id} className={c.id === conversationId ? "ga-copilot-history__current" : undefined}>
              <Link to={`${root}c/${c.id}`} aria-current={c.id === conversationId ? "page" : undefined}>
                {c.title}
              </Link>
              <Button variant="ghost" size="sm" aria-label={`Delete ${c.title}`} onClick={() => setDeleting(c)}>
                Delete
              </Button>
            </li>
          ))}
        </ul>
        <p className="ga-copilot-muted">Conversations are kept for 90 days.</p>
      </nav>

      <div className="ga-copilot-main">
        {empty ? (
          <div className="ga-copilot-welcome">
            <h1>How can I help you today?</h1>
            <ul className="ga-copilot-suggestions" aria-label="Suggestions">
              {SUGGESTIONS.map((s) => (
                <li key={s}>
                  <Button variant="secondary" onClick={() => void send(s)}>
                    {s}
                  </Button>
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <h1 className="ga-copilot-visually-hidden">Copilot</h1>
        )}

        {loading ? <Spinner label="Loading the conversation" /> : null}
        {loadError ? <ErrorPanel title="Could not load the conversation" message={loadError} onRetry={() => {
              shown.current = undefined;
              setAttempt((a) => a + 1);
            }} /> : null}

        <div role="log" aria-live="polite" aria-relevant="additions text" aria-label="Conversation">
        <ol className="ga-copilot-turns">
          {turns.map((t) => (
            <Message key={t.id} turn={t} onOpenDraft={openDraft} />
          ))}
          {pending ? (
            <li className="ga-copilot-turn ga-copilot-turn--answer">
              <p className="ga-copilot-turn__who">Copilot</p>
              {pending.reading ? <p className="ga-copilot-muted">{pending.reading}</p> : null}
              <p className="ga-copilot-turn__text">{pending.text || (pending.reading ? "" : "Thinking")}</p>
            </li>
          ) : null}
        </ol>
        </div>

        <div role="status" className="ga-copilot-step">
          {step ?? ""}
        </div>
        {error ? (
          <p className="ga-copilot-error" role="alert">
            {error}
          </p>
        ) : null}
        {drafts.failed ? (
          <p className="ga-copilot-error" role="alert">
            The draft could not be opened. Check your connection and try again.
          </p>
        ) : null}

        <form className="ga-copilot-ask" onSubmit={submit}>
          <TextArea
            label="Ask about your audits, actions and schedules"
            value={text}
            maxLength={MAX_TEXT}
            rows={3}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                void send(text);
              }
            }}
          />
          <div className="ga-copilot-ask__actions">
            <input
              ref={fileInput}
              type="file"
              accept={ACCEPT}
              multiple
              hidden
              aria-hidden="true"
              tabIndex={-1}
              onChange={(e) => {
                const files = Array.from(e.target.files ?? []);
                e.target.value = "";
                void attach(files);
              }}
            />
            <Button variant="secondary" onClick={() => fileInput.current?.click()} disabled={busy} title={FILES_RULE}>
              Attach file
            </Button>
            {pending ? (
              <Button variant="secondary" onClick={() => stop.current?.abort()}>
                Stop
              </Button>
            ) : null}
            <Button type="submit" variant="primary" disabled={busy || !text.trim()}>
              Send
            </Button>
          </div>
          <p className="ga-copilot-muted">{LABEL} Copilot reads only figures you can see.</p>
        </form>
      </div>

      {drafts.element}
      <ConfirmDialog
        open={deleting !== null}
        title="Delete conversation?"
        message={deleting ? `"${deleting.title}" and its answers are deleted now. This cannot be undone.` : ""}
        confirmLabel="Delete"
        tone="danger"
        busy={busyDelete}
        onConfirm={() => deleting && void remove(deleting)}
        onCancel={() => setDeleting(null)}
      />
    </div>
  );
}
