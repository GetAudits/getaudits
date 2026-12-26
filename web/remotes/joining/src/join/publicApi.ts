import { unwrap } from "../api/errors";
import { createClient } from "../api/generated/joining/client";
import { acceptApiJoiningJoinAcceptPost, lookApiJoiningJoinLookPost } from "../api/generated/joining/sdk.gen";
import type { JoinInWritable, LookOut } from "../api/generated/joining/types.gen";

export type { LookOut };

/** The only paths this page calls. */
export const PUBLIC_PREFIX = "/api/joining/join/";

type FetchLike = (input: string, init?: RequestInit) => Promise<Response>;

/** A fetch for this page: its own origin and the two public routes only, with no cookies or token. */
export function publicFetch(origin: string, send: FetchLike): typeof fetch {
  return async (input: RequestInfo | URL, init?: RequestInit) => {
    const request = input instanceof Request ? input : new Request(input, init);
    const url = new URL(request.url);
    if (url.origin !== origin || !url.pathname.startsWith(PUBLIC_PREFIX)) {
      throw new Error(`This page only calls ${PUBLIC_PREFIX}, not ${url.href}`);
    }
    const headers = new Headers(request.headers);
    headers.delete("authorization");
    return send(`${url.pathname}${url.search}`, {
      method: request.method,
      headers,
      body: await request.text(),
      signal: request.signal,
      credentials: "omit",
    });
  };
}

export function joinCalls(send: FetchLike = (input, init) => globalThis.fetch(input, init)) {
  const origin = window.location.origin;
  const client = createClient({ baseUrl: origin, fetch: publicFetch(origin, send) });
  return {
    look: (link: string, signal?: AbortSignal) => unwrap(lookApiJoiningJoinLookPost({ client, body: { link }, signal })),
    accept: (body: JoinInWritable) => unwrap(acceptApiJoiningJoinAcceptPost({ client, body })),
  };
}
