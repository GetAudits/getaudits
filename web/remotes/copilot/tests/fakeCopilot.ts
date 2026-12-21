import type { ApiClient } from "@getaudits/host-contract";

export type Call = { method: string; path: string; query: URLSearchParams; body: Record<string, unknown> };

export const hex = (n: number) => n.toString(16).padStart(32, "0");
export const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
export const problem = (status: number, code: string, message: string) =>
  json(status, { error: { code, message, details: null, requestId: "req-test" } });

export const NOW = "2027-01-06T09:30:00Z";
export const LABEL = "AI draft. Check it before you rely on it.";
const C = "/api/copilot";

export const CONTENT = {
  sections: [{ id: hex(60), title: "Exits", questions: [{ id: hex(61), text: "Is the exit clear?", type: "yes_no" }] }],
};

export function conversation(n: number, over: Record<string, unknown> = {}) {
  return { id: hex(200 + n), title: `Conversation ${n}`, createdAt: NOW, updatedAt: NOW, ...over };
}

export function settings(over: Record<string, unknown> = {}): Record<string, unknown> & { enabled: boolean; noticeVersion: string; acceptedVersion: string | null; acceptedAt: string | null } {
  return {
    enabled: false,
    notice: ["Questions and figures are sent to Amazon Bedrock.", "Nothing is used to train models."],
    noticeVersion: "1",
    acceptedVersion: null,
    acceptedAt: null,
    acceptedBy: null,
    provider: "Amazon Bedrock",
    region: "Asia Pacific (Mumbai)",
    usage: { used: 1200, remaining: 998800, allowance: 1000000, resetsAt: "2027-02-01T00:00:00Z" },
    ...over,
  };
}

export type ChatScript = Record<string, unknown>[] | Response;

export type FakeOptions = {
  conversations?: ReturnType<typeof conversation>[];
  messages?: Record<string, unknown>[];
  /** The events each chat request streams, one script per request, in order. */
  chats?: ChatScript[];
  settings?: Record<string, unknown>;
  failList?: boolean;
};

/** A stream of JSON lines, cut mid-line so the reader has to join the pieces. */
function ndjson(events: Record<string, unknown>[]): Response {
  const text = events.map((e) => JSON.stringify(e)).join("\n") + "\n";
  const bytes = new TextEncoder().encode(text);
  const half = Math.floor(bytes.length / 2);
  const body = new ReadableStream<Uint8Array>({
    start(ctrl) {
      ctrl.enqueue(bytes.slice(0, half));
      ctrl.enqueue(bytes.slice(half));
      ctrl.close();
    },
  });
  return new Response(body, { status: 200, headers: { "Content-Type": "application/x-ndjson" } });
}

export function answer(conversationId: string, text: string, over: Record<string, unknown> = {}) {
  return [
    { type: "start", conversationId, title: "New question" },
    { type: "tool", name: "audit_scores" },
    { type: "text", text: text.slice(0, 5) },
    { type: "text", text: text.slice(5) },
    {
      type: "done",
      messageId: hex(300),
      status: "answered",
      text,
      figures: [{ label: "Audit scores, this month", link: "/analytics/scores?period=month", tool: "audit_scores" }],
      figuresNote: null,
      drafts: [],
      label: LABEL,
      ...over,
    },
  ];
}

export function fakeCopilot(options: FakeOptions = {}) {
  const calls: Call[] = [];
  let conversations = [...(options.conversations ?? [conversation(1)])];
  const chats = [...(options.chats ?? [])];
  let current = settings(options.settings);

  async function handle(method: string, url: URL, body: Record<string, unknown>): Promise<Response> {
    const path = url.pathname;
    if (method === "GET" && path === `${C}/conversations`) {
      if (options.failList) return problem(500, "internal_error", "Something went wrong.");
      return json(200, { items: conversations, total: conversations.length });
    }
    const one = path.match(/^\/api\/copilot\/conversations\/([0-9a-f]{32})$/);
    if (one) {
      const c = conversations.find((x) => x.id === one[1]);
      if (!c) return problem(404, "not_found", "Conversation not found.");
      if (method === "DELETE") {
        conversations = conversations.filter((x) => x.id !== c.id);
        return new Response(null, { status: 204 });
      }
      return json(200, { ...c, messages: options.messages ?? [] });
    }
    if (method === "POST" && path === `${C}/chat`) {
      const next = chats.shift();
      if (!next) return problem(500, "internal_error", "No answer scripted.");
      if (next instanceof Response) return next;
      const start = next.find((e) => e.type === "start");
      if (start && !conversations.some((c) => c.id === start.conversationId)) {
        conversations = [conversation(0, { id: start.conversationId, title: body.text }), ...conversations];
      }
      return ndjson(next);
    }
    if (path === `${C}/ai-settings`) {
      if (method === "PUT") {
        const on = body.enabled === true;
        current = { ...current, enabled: on, acceptedVersion: (on ? current.noticeVersion : current.acceptedVersion) as string | null, acceptedAt: (on ? NOW : current.acceptedAt) as string | null };
      }
      return json(200, current);
    }
    if (method === "POST" && path === `${C}/conversions`) {
      const files = body.files as { fileName: string }[];
      return json(201, {
        id: hex(400),
        kind: "pdf",
        expiresAt: NOW,
        uploads: files.map((f, i) => ({ fileName: f.fileName, key: `k${i}`, upload: { url: "https://uploads.test/", fields: { key: `k${i}` } } })),
      });
    }
    if (method === "POST" && path === `${C}/conversions/${hex(400)}/draft`) {
      return json(200, { name: "Fire safety", description: "", content: CONTENT, questionCount: 1, sectionCount: 1, label: LABEL, unreadable: [] });
    }
    return problem(404, "not_found", `No fake for ${method} ${path}`);
  }

  const apiClient: ApiClient = {
    async fetch(input: string, init: RequestInit = {}) {
      const url = new URL(input, "https://host.test");
      const method = (init.method ?? "GET").toUpperCase();
      const text = typeof init.body === "string" ? init.body : "";
      const body = text ? (JSON.parse(text) as Record<string, unknown>) : {};
      calls.push({ method, path: url.pathname, query: url.searchParams, body });
      return handle(method, url, body);
    },
  };
  return { apiClient, calls, get conversations() { return conversations; }, get settings() { return current; } };
}
