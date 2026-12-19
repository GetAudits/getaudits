import { unwrap } from "../api/errors";
import { createClient, type Client } from "../api/generated/actions/client";
import {
  addEvidenceApiActionsPublicActionsActionIdEvidencePost,
  completeEvidenceApiActionsPublicEvidenceEvidenceIdCompletePost,
  endSessionApiActionsPublicSessionsEndPost,
  evidenceLinkApiActionsPublicEvidenceEvidenceIdLinkGet,
  myActionApiActionsPublicActionsActionIdGet,
  myActionsApiActionsPublicActionsGet,
  myEvidenceApiActionsPublicActionsActionIdEvidenceGet,
  removeEvidenceApiActionsPublicEvidenceEvidenceIdRemovePost,
  requestExtensionApiActionsPublicActionsActionIdExtensionsPost,
  resolutionApiActionsPublicActionsActionIdResolutionPut,
  sendCodeApiActionsPublicCodesPost,
  startApiActionsPublicActionsActionIdStartPost,
  startSessionApiActionsPublicSessionsPost,
  submitApiActionsPublicActionsActionIdSubmitPost,
} from "../api/generated/actions/sdk.gen";
import type { EvidenceOut, PublicActionOut, ResolutionIn, SessionOut } from "../api/generated/actions/types.gen";

export type { EvidenceOut, PublicActionOut, SessionOut };

/** The only path the assignee page calls (FR-006-21, 22). */
export const PUBLIC_PREFIX = "/api/actions/public/";

/** What the server says for a wrong or expired code, and for an ended session (public.py). */
export const INVALID_CODE_TEXT = "The code is wrong or has expired. Ask for a new code if you need one.";
export const SESSION_ENDED_TEXT = "Your session has ended; sign in again";

type FetchLike = (input: string, init?: RequestInit) => Promise<Response>;

/**
 * A fetch for the generated client that only calls the public API on this page's own origin,
 * adds `Authorization: ThirdParty <token>` once signed in and never sends cookies. The token
 * lives in memory only: it is not the host's token and is never stored (plan A21).
 */
export function publicFetch(
  getToken: () => string | null,
  origin: string = window.location.origin,
  send: FetchLike = (input, init) => globalThis.fetch(input, init),
): typeof fetch {
  return async (input: RequestInfo | URL, init?: RequestInit) => {
    const request = input instanceof Request ? input : new Request(input, init);
    const url = new URL(request.url);
    if (url.origin !== origin || !url.pathname.startsWith(PUBLIC_PREFIX)) {
      throw new Error(`This page only calls ${PUBLIC_PREFIX}, not ${url.href}`);
    }
    const headers = new Headers(request.headers);
    headers.delete("authorization");
    const token = getToken();
    if (token) headers.set("authorization", `ThirdParty ${token}`);
    const method = request.method.toUpperCase();
    const body = method === "GET" || method === "HEAD" ? undefined : await request.text();
    return send(`${url.pathname}${url.search}`, {
      method,
      headers,
      body: body === "" ? undefined : body,
      signal: request.signal,
      credentials: "omit",
    });
  };
}

/** A generated actions client for the public API, holding the session token in memory. */
export function createPublicClient(getToken: () => string | null): Client {
  const origin = window.location.origin;
  return createClient({ baseUrl: origin, fetch: publicFetch(getToken, origin) });
}

/** Every call the assignee page makes. */
export function publicCalls(client: Client) {
  return {
    sendCode: (tenantId: string, email: string) =>
      unwrap(sendCodeApiActionsPublicCodesPost({ client, body: { tenantId, email } })),
    signIn: (tenantId: string, email: string, code: string) =>
      unwrap(startSessionApiActionsPublicSessionsPost({ client, body: { tenantId, email, code } })),
    signOut: () => unwrap(endSessionApiActionsPublicSessionsEndPost({ client })),
    list: (tab: "todo" | "closed", signal?: AbortSignal) =>
      unwrap(myActionsApiActionsPublicActionsGet({ client, query: { tab }, signal })),
    get: (id: string, signal?: AbortSignal) =>
      unwrap(myActionApiActionsPublicActionsActionIdGet({ client, path: { action_id: id }, signal })),
    evidence: (id: string, signal?: AbortSignal) =>
      unwrap(myEvidenceApiActionsPublicActionsActionIdEvidenceGet({ client, path: { action_id: id }, signal })),
    start: (id: string) => unwrap(startApiActionsPublicActionsActionIdStartPost({ client, path: { action_id: id } })),
    saveResolution: (id: string, body: ResolutionIn) =>
      unwrap(resolutionApiActionsPublicActionsActionIdResolutionPut({ client, path: { action_id: id }, body })),
    submit: (id: string) => unwrap(submitApiActionsPublicActionsActionIdSubmitPost({ client, path: { action_id: id } })),
    requestExtension: (id: string, requestedDueAt: string, reason: string) =>
      unwrap(
        requestExtensionApiActionsPublicActionsActionIdExtensionsPost({
          client,
          path: { action_id: id },
          body: { requestedDueAt, reason },
        }),
      ),
    addNote: (id: string, note: string) =>
      unwrap(addEvidenceApiActionsPublicActionsActionIdEvidencePost({ client, path: { action_id: id }, body: { kind: "note", note } })),
    /** The upload steps for `uploadEvidence` (evidenceFiles.ts). */
    upload: (id: string) => ({
      add: (body: { kind: "photo" | "file"; fileName: string; contentType: string; size: number }) =>
        unwrap(addEvidenceApiActionsPublicActionsActionIdEvidencePost({ client, path: { action_id: id }, body })),
      complete: (evidenceId: string) =>
        unwrap(completeEvidenceApiActionsPublicEvidenceEvidenceIdCompletePost({ client, path: { evidence_id: evidenceId } })),
      remove: (evidenceId: string) =>
        unwrap(removeEvidenceApiActionsPublicEvidenceEvidenceIdRemovePost({ client, path: { evidence_id: evidenceId } })),
    }),
    link: (evidenceId: string) =>
      unwrap(evidenceLinkApiActionsPublicEvidenceEvidenceIdLinkGet({ client, path: { evidence_id: evidenceId } })),
  };
}

export type PublicCalls = ReturnType<typeof publicCalls>;

/** The organisation id from the emailed link (`?tenant=`), or null when it is missing or malformed. */
export function tenantFromSearch(search: string): string | null {
  const tenant = new URLSearchParams(search).get("tenant");
  return tenant && /^[0-9a-f]{32}$/.test(tenant) ? tenant : null;
}

/** A light email check before asking for a code; the server checks properly. */
export function emailProblem(email: string): string | null {
  if (!email) return "Enter your email address.";
  if (email.length > 254 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) return "Enter a valid email address.";
  return null;
}
