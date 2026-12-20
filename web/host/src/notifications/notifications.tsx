import { useHost, type ApiClient } from "@getaudits/host-contract";
import { Button, useToast } from "@getaudits/ui-kit";
import { useCallback, useEffect, useState } from "react";
import { useRemotes } from "../remotes/RemotesProvider";

/** The remote whose service serves notifications; the host shows its count and banners. */
export const NOTIFICATIONS_REMOTE = "notifications";
/** How often the host asks for the unread count (006 plan A21, research R8). */
export const UNREAD_POLL_MS = 60_000;

/** Whether the loaded manifest lists the notifications remote; without it nothing is asked. */
export function useNotificationsListed(): boolean {
  const { state } = useRemotes();
  return state.status === "ready" && state.manifest.remotes.some((r) => r.name === NOTIFICATIONS_REMOTE);
}

async function readJson<T>(apiClient: ApiClient, path: string, init?: RequestInit): Promise<T | null> {
  try {
    const res = await apiClient.fetch(path, init);
    if (!res.ok) return null;
    return (await res.json()) as T;
  } catch {
    return null;
  }
}

/**
 * The person's unread notification count, or null while unknown. Asked on load, every minute,
 * when the window regains focus, and when the notifications remote says something changed. A
 * failed request keeps the last count: the badge is a hint, the list is the record.
 */
export function useUnreadCount(): number | null {
  const { apiClient, on } = useHost();
  const listed = useNotificationsListed();
  const [count, setCount] = useState<number | null>(null);

  const refresh = useCallback(async () => {
    const body = await readJson<{ count?: unknown }>(apiClient, "/api/notifications/me/unread-count");
    if (body && typeof body.count === "number") setCount(body.count);
  }, [apiClient]);

  useEffect(() => {
    if (!listed) return;
    void refresh();
    const timer = window.setInterval(() => void refresh(), UNREAD_POLL_MS);
    const onFocus = () => void refresh();
    window.addEventListener("focus", onFocus);
    const off = on("notifications-changed", () => void refresh());
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("focus", onFocus);
      off();
    };
  }, [listed, refresh, on]);

  return listed ? count : null;
}

type Banner = { id: string; message: string };

/**
 * Broadcast banners for the signed-in person (FR-006-39), read once per page load. Each has an
 * Acknowledge button; acknowledging hides it (a daily broadcast shows again the next UTC day).
 */
export function BroadcastBanners() {
  const { apiClient } = useHost();
  const listed = useNotificationsListed();
  const toast = useToast();
  const [banners, setBanners] = useState<Banner[]>([]);
  const [busy, setBusy] = useState<string | null>(null);

  useEffect(() => {
    if (!listed) return;
    let live = true;
    void readJson<{ items?: Banner[] }>(apiClient, "/api/notifications/me/broadcasts").then((body) => {
      if (live && Array.isArray(body?.items)) setBanners(body.items.filter((b) => typeof b.id === "string" && typeof b.message === "string"));
    });
    return () => {
      live = false;
    };
  }, [apiClient, listed]);

  async function acknowledge(banner: Banner) {
    setBusy(banner.id);
    try {
      const res = await apiClient.fetch(`/api/notifications/me/broadcasts/${encodeURIComponent(banner.id)}/acknowledge`, { method: "POST" });
      if (!res.ok && res.status !== 404) throw new Error(`HTTP ${res.status}`);
      setBanners((list) => list.filter((b) => b.id !== banner.id));
    } catch {
      toast.show({ tone: "error", message: "Could not acknowledge the message. Try again." });
    } finally {
      setBusy(null);
    }
  }

  if (banners.length === 0) return null;
  return (
    <section className="ga-broadcasts" aria-label="Announcements">
      {banners.map((b) => (
        <div key={b.id} className="ga-broadcast" role="status">
          <p className="ga-broadcast__message">{b.message}</p>
          <Button size="sm" variant="secondary" loading={busy === b.id} aria-label={`Acknowledge: ${b.message}`} onClick={() => void acknowledge(b)}>
            Acknowledge
          </Button>
        </div>
      ))}
    </section>
  );
}
