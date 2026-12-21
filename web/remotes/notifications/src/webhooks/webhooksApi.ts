import type { NotificationsClient } from "../api/client";
import { unwrap } from "../api/errors";
import {
  archiveWebhookApiNotificationsWebhooksWebhookIdArchivePost,
  createWebhookApiNotificationsWebhooksPost,
  deliveryLogApiNotificationsWebhooksWebhookIdDeliveriesGet,
  editWebhookApiNotificationsWebhooksWebhookIdPut,
  getWebhookApiNotificationsWebhooksWebhookIdGet,
  listWebhooksApiNotificationsWebhooksGet,
  restoreWebhookApiNotificationsWebhooksWebhookIdRestorePost,
  rotateSecretApiNotificationsWebhooksWebhookIdRotateSecretPost,
  sendTestApiNotificationsWebhooksWebhookIdTestPost,
  webhookEventsApiNotificationsWebhooksEventsGet,
} from "../api/generated/notifications/sdk.gen";
import type { AttemptOut, EventOut, PageAttemptOut, WebhookCreatedOut, WebhookIn, WebhookOut } from "../api/generated/notifications/types.gen";

export type { AttemptOut, EventOut, WebhookIn, WebhookOut };

/** A webhook as the shared list shows it: archived ones on their own tab. */
export type WebhookRow = WebhookOut & { archived: boolean };

export const listWebhooks = (client: NotificationsClient, archived: boolean, signal: AbortSignal): Promise<WebhookRow[]> =>
  unwrap(listWebhooksApiNotificationsWebhooksGet({ client, signal, query: { archived } })).then((r) =>
    r.items.map((w) => ({ ...w, archived: w.status === "archived" })),
  );

export const webhookEvents = (client: NotificationsClient, signal: AbortSignal): Promise<EventOut[]> =>
  unwrap(webhookEventsApiNotificationsWebhooksEventsGet({ client, signal }));

export const getWebhook = (client: NotificationsClient, id: string, signal: AbortSignal): Promise<WebhookOut> =>
  unwrap(getWebhookApiNotificationsWebhooksWebhookIdGet({ client, signal, path: { webhook_id: id } }));

export const createWebhook = (client: NotificationsClient, body: WebhookIn): Promise<WebhookCreatedOut> =>
  unwrap(createWebhookApiNotificationsWebhooksPost({ client, body }));

export const editWebhook = (client: NotificationsClient, id: string, body: WebhookIn): Promise<WebhookOut> =>
  unwrap(editWebhookApiNotificationsWebhooksWebhookIdPut({ client, path: { webhook_id: id }, body }));

export const archiveWebhook = (client: NotificationsClient, id: string) =>
  unwrap(archiveWebhookApiNotificationsWebhooksWebhookIdArchivePost({ client, path: { webhook_id: id } }));

export const restoreWebhook = (client: NotificationsClient, id: string) =>
  unwrap(restoreWebhookApiNotificationsWebhooksWebhookIdRestorePost({ client, path: { webhook_id: id } }));

export const rotateSecret = (client: NotificationsClient, id: string) =>
  unwrap(rotateSecretApiNotificationsWebhooksWebhookIdRotateSecretPost({ client, path: { webhook_id: id } }));

export const sendTest = (client: NotificationsClient, id: string): Promise<AttemptOut> =>
  unwrap(sendTestApiNotificationsWebhooksWebhookIdTestPost({ client, path: { webhook_id: id } }));

export const deliveryLog = (client: NotificationsClient, id: string, page: number, size: number, signal: AbortSignal): Promise<PageAttemptOut> =>
  unwrap(deliveryLogApiNotificationsWebhooksWebhookIdDeliveriesGet({ client, signal, path: { webhook_id: id }, query: { page, size } }));

export function statusText(w: WebhookOut): string {
  if (w.status === "active") return "Active";
  if (w.status === "archived") return "Archived";
  return w.pausedReason === "failures" ? "Paused after 20 failed tries" : "Paused";
}

/** What one try came to, in words. */
export function attemptText(a: AttemptOut): string {
  if (a.ok) return `Delivered (${a.statusCode})`;
  if (a.statusCode !== null && a.statusCode !== undefined) return `Failed (${a.statusCode})`;
  return `Failed: ${a.error ?? "no answer"}`;
}

export const STATE_TEXT: Record<AttemptOut["deliveryState"], string> = {
  delivered: "Delivered",
  pending: "Will try again",
  given_up: "Gave up",
};

/** The same checks as the service, before sending (FR-009-31, FR-009-32). */
export function webhookProblems(d: { name: string; url: string; events: string[] }): Partial<Record<"name" | "url" | "events", string>> {
  const out: Partial<Record<"name" | "url" | "events", string>> = {};
  if (!d.name.trim()) out.name = "Enter a name.";
  else if (d.name.trim().length > 100) out.name = "Use at most 100 characters.";
  const url = d.url.trim();
  if (!url) out.url = "Enter the address that receives the events.";
  else if (!/^https:\/\/[^\s/?#]+/i.test(url)) out.url = "The address must start with https://";
  else if (url.length > 2000) out.url = "Use at most 2000 characters.";
  if (d.events.length === 0) out.events = "Choose at least one event.";
  return out;
}
