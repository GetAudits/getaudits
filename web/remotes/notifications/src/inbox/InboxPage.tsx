import { useHost } from "@getaudits/host-contract";
import { Button, EmptyState, ErrorPanel, PageHeader, Pagination, Spinner, Switch, useToast } from "@getaudits/ui-kit";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { useNotificationsClient } from "../api/client";
import { isAbort, problemOf, unwrap, type ApiProblem } from "../api/errors";
import { markAllReadApiNotificationsMeNotificationsReadAllPost, markReadApiNotificationsMeNotificationsItemIdReadPost, myNotificationsApiNotificationsMeNotificationsGet } from "../api/generated/notifications/sdk.gen";
import type { ItemOut, PageItemOut } from "../api/generated/notifications/types.gen";
import { When } from "../shared/When";

/** Only paths inside GetAudits open from a notification; anything else is shown without a link. */
export function safeLink(link: string | null | undefined): string | null {
  return link && link.startsWith("/") && !link.startsWith("//") ? link : null;
}

/** The person's in-app notifications: newest first, unread marked, read singly or all (FR-006-36). */
export function InboxPage() {
  const client = useNotificationsClient();
  const host = useHost();
  const toast = useToast();
  const [unread, setUnread] = useState(false);
  const [page, setPage] = useState({ page: 1, size: 25 });
  const [data, setData] = useState<PageItemOut | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    setError(null);
    unwrap(myNotificationsApiNotificationsMeNotificationsGet({ client, signal: controller.signal, query: { unread, page: page.page, size: page.size } })).then(setData, (err: unknown) => {
      if (!isAbort(err)) setError(problemOf(err));
    });
    return () => controller.abort();
  }, [client, unread, page, attempt]);

  async function markRead(item: ItemOut) {
    try {
      await unwrap(markReadApiNotificationsMeNotificationsItemIdReadPost({ client, path: { item_id: item.id } }));
      setData((d) => (d ? { ...d, items: d.items.map((i) => (i.id === item.id ? { ...i, read: true } : i)) } : d));
      host.notificationsChanged();
    } catch (err) {
      toast.show({ tone: "error", message: problemOf(err).message });
    }
  }

  async function markAll() {
    setBusy(true);
    try {
      const res = await unwrap(markAllReadApiNotificationsMeNotificationsReadAllPost({ client }));
      toast.show({ tone: "success", message: res.updated === 1 ? "1 notification marked as read" : `${res.updated} notifications marked as read` });
      setAttempt((n) => n + 1);
      host.notificationsChanged();
    } catch (err) {
      toast.show({ tone: "error", message: problemOf(err).message });
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader
        title="My notifications"
        description="What has happened since you last looked. Notifications are kept for 90 days."
        actions={
          <Button variant="secondary" disabled={busy || !data?.items.some((i) => !i.read)} onClick={() => void markAll()}>
            Mark all as read
          </Button>
        }
      />
      <div className="ga-toolbar">
        <Switch
          label="Show"
          options={[
            { value: "all", label: "All" },
            { value: "unread", label: "Unread" },
          ]}
          value={unread ? "unread" : "all"}
          onChange={(v) => {
            setUnread(v === "unread");
            setPage((p) => ({ ...p, page: 1 }));
          }}
        />
      </div>
      {error ? (
        <ErrorPanel title="Could not load your notifications" message={error.message} code={error.code} onRetry={() => setAttempt((n) => n + 1)} />
      ) : !data ? (
        <Spinner label="Loading notifications" />
      ) : data.items.length === 0 ? (
        <EmptyState title={unread ? "No unread notifications" : "No notifications yet"} />
      ) : (
        <>
          <ul className="ga-notice-list" aria-label="Notifications">
            {data.items.map((item) => {
              const to = safeLink(item.link);
              return (
                <li key={item.id} className={item.read ? "ga-notice" : "ga-notice ga-notice--unread"}>
                  <div>
                    <p className="ga-notice__title">
                      {item.read ? null : <span className="ga-visually-hidden">Unread: </span>}{" "}
                      {to ? (
                        <Link to={to} onClick={() => (item.read ? undefined : void markRead(item))}>
                          {item.title}
                        </Link>
                      ) : (
                        item.title
                      )}
                    </p>
                    {item.body ? <p className="ga-notice__body">{item.body}</p> : null}
                    <p className="ga-notice__meta">
                      <When value={item.createdAt} />
                    </p>
                  </div>
                  {item.read ? null : (
                    <Button size="sm" variant="secondary" aria-label={`Mark ${item.title} as read`} onClick={() => void markRead(item)}>
                      Mark as read
                    </Button>
                  )}
                </li>
              );
            })}
          </ul>
          <Pagination page={data.page} size={data.size} total={data.total} onChange={(p, s) => setPage({ page: p, size: s })} />
        </>
      )}
    </>
  );
}
