import type { ApiClient } from "@getaudits/host-contract";
import { ApiFailure, toProblem } from "../api/errors";
import type { ChatDraft, Figure } from "../api/generated/copilot/types.gen";

/** The events of one answer, as `POST /api/copilot/chat` streams them (JSON lines, 010 T7). */
export type ChatEvent =
  | { type: "start"; conversationId: string; title: string }
  | { type: "text"; text: string }
  | { type: "tool"; name: string }
  | { type: "reset" }
  | {
      type: "done";
      messageId: string;
      status: "answered" | "refused" | "failed";
      text: string;
      figures: Figure[];
      figuresNote: string | null;
      drafts: ChatDraft[];
      label: string;
    }
  | { type: "error"; code: string; message: string };

const KNOWN = new Set(["start", "text", "tool", "reset", "done", "error"]);

/** Splits a body stream into JSON lines and hands each known event on, in order. */
export async function readEvents(body: ReadableStream<Uint8Array>, onEvent: (event: ChatEvent) => void): Promise<void> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffered = "";
  const emit = (line: string) => {
    if (!line.trim()) return;
    let event: unknown;
    try {
      event = JSON.parse(line);
    } catch {
      return;
    }
    if (event && typeof event === "object" && KNOWN.has((event as { type?: string }).type ?? "")) {
      onEvent(event as ChatEvent);
    }
  };
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffered += decoder.decode(value, { stream: true });
    let cut = buffered.indexOf("\n");
    while (cut >= 0) {
      emit(buffered.slice(0, cut));
      buffered = buffered.slice(cut + 1);
      cut = buffered.indexOf("\n");
    }
  }
  emit(buffered + decoder.decode());
}

/**
 * Asks Copilot and streams the answer's events. The request goes through the host, which adds
 * the token and the access grant; a refusal before the stream (403, 404, 429) throws ApiFailure.
 */
export async function ask(
  apiClient: ApiClient,
  body: { text: string; conversationId?: string },
  onEvent: (event: ChatEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  let res: Response;
  try {
    res = await apiClient.fetch("/api/copilot/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/x-ndjson" },
      body: JSON.stringify(body),
      signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    throw new ApiFailure({
      status: 0,
      code: "network_error",
      message: "Could not reach the server. Check your connection and try again.",
      fieldErrors: {},
    });
  }
  if (!res.ok || !res.body) {
    const error = await res.json().catch(() => null);
    throw new ApiFailure(toProblem(error, res));
  }
  await readEvents(res.body, onEvent);
}
