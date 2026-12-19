/**
 * Access grants for module services (ADR-005, feature 003 plan A3).
 *
 * The platform signs a short-lived grant per service; the host keeps one per service, renews it
 * when under a minute is left, and adds it to that service's calls. Remotes never see it.
 */

export const GRANT_HEADER = "X-Access-Grant";
const RENEW_BEFORE_MS = 60_000;

export interface GrantSource {
  /** The grant for `service`, or null if the platform would not give one. */
  get(service: string, options?: { force?: boolean }): Promise<string | null>;
  clear(): void;
}

export type GrantCacheOptions = {
  baseUrl: string;
  getToken: () => Promise<string | null>;
  fetchImpl?: typeof fetch;
  now?: () => number;
};

type Entry = { grant: string; expiresAt: number };

export function createGrantCache({
  baseUrl,
  getToken,
  fetchImpl = (...args) => fetch(...args),
  now = () => Date.now(),
}: GrantCacheOptions): GrantSource {
  const entries = new Map<string, Entry>();
  const pending = new Map<string, Promise<string | null>>();

  async function load(service: string): Promise<string | null> {
    const token = await getToken();
    const headers = new Headers({ Accept: "application/json" });
    if (token) headers.set("Authorization", `Bearer ${token}`);
    const res = await fetchImpl(
      `${baseUrl}/api/platform/me/access-grant?service=${encodeURIComponent(service)}`,
      { headers },
    );
    if (!res.ok) {
      entries.delete(service);
      return null;
    }
    const body = (await res.json()) as { grant?: string; expiresAt?: string };
    const expiresAt = body.expiresAt ? Date.parse(body.expiresAt) : NaN;
    if (!body.grant || Number.isNaN(expiresAt)) return null;
    entries.set(service, { grant: body.grant, expiresAt });
    return body.grant;
  }

  return {
    async get(service, options = {}) {
      const entry = entries.get(service);
      if (!options.force && entry && entry.expiresAt - now() > RENEW_BEFORE_MS) return entry.grant;
      const inFlight = pending.get(service);
      if (inFlight) return inFlight;
      const request = load(service).finally(() => pending.delete(service));
      pending.set(service, request);
      return request;
    },
    clear() {
      entries.clear();
      pending.clear();
    },
  };
}

/** The module service a path belongs to (`/api/forms/...` gives `forms`), or null for platform. */
export function moduleServiceOf(path: string): string | null {
  const match = /^\/api\/([a-z][a-z0-9-]*)\//.exec(path);
  if (!match || match[1] === "platform") return null;
  return match[1] ?? null;
}
