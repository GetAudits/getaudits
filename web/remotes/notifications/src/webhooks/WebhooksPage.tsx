import { useCan } from "@getaudits/host-contract";
import {
  Button,
  ConfirmDialog,
  DataTable,
  EmptyState,
  ErrorPanel,
  PageHeader,
  Spinner,
  Status,
  useToast,
  type Column,
  type StatusTone,
  type TableQuery,
} from "@getaudits/ui-kit";
import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { useNotificationsClient } from "../api/client";
import { isAbort, problemOf, type ApiProblem } from "../api/errors";
import { SETTINGS } from "../features";
import { ArchivableList, PAGE_SIZES } from "../shared/ArchivableList";
import { When } from "../shared/When";
import { SecretDialog, WebhookDialog } from "./WebhookDialogs";
import {
  archiveWebhook,
  attemptText,
  deliveryLog,
  getWebhook,
  listWebhooks,
  restoreWebhook,
  rotateSecret,
  sendTest,
  STATE_TEXT,
  statusText,
  webhookEvents,
  type AttemptOut,
  type EventOut,
  type WebhookOut,
  type WebhookRow,
} from "./webhooksApi";
import "./webhooks.css";

function useEvents() {
  const client = useNotificationsClient();
  const [events, setEvents] = useState<EventOut[] | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setError(null);
    webhookEvents(client, controller.signal).then(setEvents, (err: unknown) => {
      if (!isAbort(err)) setError(problemOf(err));
    });
    return () => controller.abort();
  }, [client, attempt]);
  return { events, error, retry: () => setAttempt((n) => n + 1) };
}

/** Says how a Send test went, in a toast. */
function useSendTest() {
  const client = useNotificationsClient();
  const toast = useToast();
  const [busy, setBusy] = useState<string | null>(null);
  async function test(w: WebhookOut, after?: () => void) {
    setBusy(w.id);
    try {
      const result = await sendTest(client, w.id);
      toast.show({ tone: result.ok ? "success" : "error", message: `Test to ${w.name}: ${attemptText(result)}` });
      after?.();
    } catch (err) {
      toast.show({ tone: "error", message: problemOf(err).message });
    } finally {
      setBusy(null);
    }
  }
  return { busy, test };
}

function webhookTone(w: WebhookOut): StatusTone {
  if (w.status === "archived") return "quiet";
  return w.status === "active" ? "ok" : "wait";
}

/** Webhooks: active and archived, add, change, pause, Send test (FR-009-31). */
export function WebhooksPage({ root }: { root: string }) {
  const client = useNotificationsClient();
  const canEdit = useCan(SETTINGS.edit);
  const { events, error: eventsError, retry } = useEvents();
  const [version, setVersion] = useState(0);
  const [editing, setEditing] = useState<{ webhook: WebhookOut | null } | null>(null);
  const [secret, setSecret] = useState<{ name: string; secret: string } | null>(null);
  const { busy, test } = useSendTest();
  const load = useCallback((archived: boolean, signal: AbortSignal) => listWebhooks(client, archived, signal), [client]);
  const labels = new Map((events ?? []).map((e) => [e.kind, e.label]));

  const columns: Column<WebhookRow>[] = [
    {
      key: "name",
      header: "Name",
      render: (w) => (
        <>
          <Link to={`${root}webhooks/${w.id}`}>{w.name}</Link>
          <span className="ga-sub ga-webhook-url">{w.url}</span>
        </>
      ),
    },
    { key: "events", header: "Events", render: (w) => w.events.map((e) => labels.get(e) ?? e).join(", ") },
    {
      key: "last",
      header: "Last try",
      render: (w) =>
        w.lastAttemptAt ? (
          <>
            <When value={w.lastAttemptAt} /> {w.lastStatusCode ? `(${w.lastStatusCode})` : "(no answer)"}
          </>
        ) : (
          "None yet"
        ),
    },
    { key: "status", header: "Status", render: (w) => <Status tone={webhookTone(w)}>{statusText(w)}</Status> },
  ];

  return (
    <>
      <ArchivableList
        title="Webhooks"
        description="Tell another system the moment something happens."
        noun="webhooks"
        addLabel="Add webhook"
        actions={SETTINGS}
        load={load}
        columns={columns}
        archive={(id) => archiveWebhook(client, id)}
        restore={(id) => restoreWebhook(client, id)}
        onAdd={() => setEditing({ webhook: null })}
        onEdit={(w) => setEditing({ webhook: w })}
        version={version}
        ready={events !== null}
        archiveMessage="No more events are sent to it. Its delivery log stays."
        restoreMessage="It comes back paused; turn it on when the address is ready."
        notice={eventsError ? <ErrorPanel title="Could not load the events" message={eventsError.message} code={eventsError.code} onRetry={retry} /> : null}
        extraActions={(w) =>
          canEdit ? (
            <Button size="sm" variant="secondary" aria-label={`Send test to ${w.name}`} loading={busy === w.id} onClick={() => void test(w, () => setVersion((n) => n + 1))}>
              Send test
            </Button>
          ) : null
        }
      />
      {editing && events ? (
        <WebhookDialog
          webhook={editing.webhook}
          events={events}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            setVersion((n) => n + 1);
          }}
          onSecret={(name, value) => setSecret({ name, secret: value })}
        />
      ) : null}
      {secret ? <SecretDialog name={secret.name} secret={secret.secret} onClose={() => setSecret(null)} /> : null}
    </>
  );
}

/** One webhook: its secret hint, Send test, Rotate secret and every try (FR-009-31). */
export function WebhookLogPage({ root }: { root: string }) {
  const client = useNotificationsClient();
  const toast = useToast();
  const canEdit = useCan(SETTINGS.edit);
  const id = useParams().webhookId ?? "";
  const [webhook, setWebhook] = useState<WebhookOut | null>(null);
  const [page, setPage] = useState({ page: 1, size: 25 });
  const [log, setLog] = useState<{ items: AttemptOut[]; total: number } | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [rotating, setRotating] = useState(false);
  const [busy, setBusy] = useState(false);
  const [secret, setSecret] = useState<string | null>(null);
  const { busy: testing, test } = useSendTest();

  useEffect(() => {
    const controller = new AbortController();
    setError(null);
    Promise.all([getWebhook(client, id, controller.signal), deliveryLog(client, id, page.page, page.size, controller.signal)]).then(
      ([w, l]) => {
        setWebhook(w);
        setLog(l);
      },
      (err: unknown) => {
        if (!isAbort(err)) setError(problemOf(err));
      },
    );
    return () => controller.abort();
  }, [client, id, page, attempt]);

  async function rotate() {
    setBusy(true);
    try {
      const out = await rotateSecret(client, id);
      setRotating(false);
      setSecret(out.secret);
      setAttempt((n) => n + 1);
    } catch (err) {
      toast.show({ tone: "error", message: problemOf(err).message });
    } finally {
      setBusy(false);
    }
  }

  const back = <Link data-back to={`${root}webhooks`}>Back to webhooks</Link>;
  if (error)
    return (
      <>
        <p>{back}</p>
        <ErrorPanel title="Could not load the webhook" message={error.message} code={error.code} onRetry={() => setAttempt((n) => n + 1)} />
      </>
    );
  if (!webhook || !log) return <Spinner label="Loading the webhook" />;

  const columns: Column<AttemptOut>[] = [
    { key: "at", header: "Time", render: (a) => <When value={a.at} /> },
    { key: "event", header: "Event", render: (a) => (a.test ? `${a.eventKind} (test)` : a.eventKind) },
    { key: "result", header: "Result", render: (a) => <Status tone={a.ok ? "ok" : "bad"}>{attemptText(a)}</Status> },
    { key: "duration", header: "Duration", render: (a) => `${a.durationMs} ms` },
    { key: "attempt", header: "Try", render: (a) => String(a.attempt) },
    { key: "state", header: "Delivery", render: (a) => STATE_TEXT[a.deliveryState] },
  ];
  const archived = webhook.status === "archived";

  return (
    <>
      <p>{back}</p>
      <PageHeader
        title={webhook.name}
        description={<span className="ga-webhook-url">{webhook.url}</span>}
        actions={
          canEdit && !archived ? (
            <>
              <Button variant="secondary" loading={testing === webhook.id} onClick={() => void test(webhook, () => setAttempt((n) => n + 1))}>
                Send test
              </Button>
              <Button variant="secondary" onClick={() => setRotating(true)}>
                Rotate secret
              </Button>
            </>
          ) : null
        }
      />
      <dl className="ga-facts">
        <div>
          <dt>Status</dt>
          <dd>
            <Status tone={webhookTone(webhook)}>{statusText(webhook)}</Status>
          </dd>
        </div>
        <div>
          <dt>Events</dt>
          <dd>{webhook.events.join(", ")}</dd>
        </div>
        <div>
          <dt>Secret</dt>
          <dd>Ends in {webhook.secretHint}</dd>
        </div>
      </dl>
      <DataTable
        caption="Delivery log"
        columns={columns}
        rows={log.items}
        getRowId={(a) => a.id}
        page={page.page}
        size={page.size}
        total={log.total}
        sizeOptions={PAGE_SIZES}
        onChange={(t: TableQuery) => setPage({ page: t.page, size: t.size })}
        emptyState={<EmptyState title="Nothing sent yet" description="Tries appear here, newest first. Send a test to check the address." />}
      />
      {rotating ? (
        <ConfirmDialog
          open
          title={`Rotate the secret of ${webhook.name}?`}
          message="The current secret stops working at once. Update the receiver with the new one."
          confirmLabel="Rotate secret"
          tone="danger"
          busy={busy}
          onConfirm={() => void rotate()}
          onCancel={() => setRotating(false)}
        />
      ) : null}
      {secret ? <SecretDialog name={webhook.name} secret={secret} onClose={() => setSecret(null)} /> : null}
    </>
  );
}
