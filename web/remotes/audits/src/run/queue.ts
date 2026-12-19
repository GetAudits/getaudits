/**
 * The run screen's save queue (005 T14; FR-005-13 to 15; BR-005-06; plan A9, A14).
 *
 * Every change to an answer or note joins the queue, which keeps it on the device first and sends
 * it within the debounce time. Changes to the same question merge, so the latest one wins. One
 * batch is in flight at a time and carries the revision it was based on; the service accepts it
 * only on the current revision. When the connection is down the queue waits and tries again
 * with back-off (1, 2, 5, 10, 30 seconds); a stale revision stops it and asks the user to reload
 * the latest answers, so nothing is overwritten silently.
 */

export type Change = {
  questionId: string;
  /** Present to set the answer; absent when only the note changes. */
  value?: unknown;
  clear?: boolean;
  /** Present to set the note; "" removes it. */
  note?: string;
};

/** What waits on the device for one audit. */
export type Pending = { baseRevision: number; changes: Change[] };

/** Where waiting changes are kept: IndexedDB in the browser, memory in tests (plan A14). */
export interface PendingStore {
  load(auditId: string): Promise<Pending | null>;
  save(auditId: string, pending: Pending): Promise<void>;
  clear(auditId: string): Promise<void>;
}

export type SaveStatus = "saved" | "saving" | "waiting" | "offline" | "error" | "conflict";

export type SendResult = { revision: number };

/** Why a send failed, as the queue needs to know it. */
export type SendFailure =
  | { kind: "offline" }
  | { kind: "stale"; revision: number }
  | { kind: "error"; message: string };

export type QueueOptions = {
  debounceMs?: number;
  delays?: number[];
  isOnline?: () => boolean;
  setTimer?: (fn: () => void, ms: number) => unknown;
  clearTimer?: (handle: unknown) => void;
};

export type QueueState = {
  status: SaveStatus;
  /** Changes on the device not yet accepted by the service. */
  waiting: number;
  revision: number;
  message?: string;
};

export const BACK_OFF = [1000, 2000, 5000, 10000, 30000];

/** Merge `next` into `changes`: one entry per question, the latest value and note winning. */
export function merge(changes: Change[], next: Change): Change[] {
  const index = changes.findIndex((c) => c.questionId === next.questionId);
  if (index < 0) return [...changes, { ...next }];
  const merged: Change = { ...changes[index]! };
  if (next.clear) {
    delete merged.value;
    merged.clear = true;
  } else if ("value" in next) {
    merged.value = next.value;
    delete merged.clear;
  }
  if (next.note !== undefined) merged.note = next.note;
  const out = [...changes];
  out[index] = merged;
  return out;
}

export class SaveQueue {
  private queued: Change[] = [];
  private inFlight: Change[] | null = null;
  private attempt = 0;
  private timer: unknown = null;
  private state: QueueState;
  private listeners = new Set<(s: QueueState) => void>();
  private stopped = false;
  private readonly debounceMs: number;
  private readonly delays: number[];
  private readonly isOnline: () => boolean;
  private readonly setTimer: (fn: () => void, ms: number) => unknown;
  private readonly clearTimer: (handle: unknown) => void;

  constructor(
    private readonly auditId: string,
    revision: number,
    private readonly send: (baseRevision: number, changes: Change[]) => Promise<SendResult>,
    private readonly store: PendingStore,
    options: QueueOptions = {},
  ) {
    this.debounceMs = options.debounceMs ?? 800;
    this.delays = options.delays ?? BACK_OFF;
    this.isOnline = options.isOnline ?? (() => (typeof navigator === "undefined" ? true : navigator.onLine));
    this.setTimer = options.setTimer ?? ((fn, ms) => setTimeout(fn, ms));
    this.clearTimer = options.clearTimer ?? ((h) => clearTimeout(h as ReturnType<typeof setTimeout>));
    this.state = { status: "saved", waiting: 0, revision };
  }

  /** Changes kept on the device from an earlier visit, to send first (FR-005-14). */
  async restore(): Promise<Change[]> {
    const pending = await this.store.load(this.auditId);
    if (!pending || pending.changes.length === 0) return [];
    if (pending.baseRevision !== this.state.revision) {
      // The audit moved on elsewhere: sending would be refused, so say so and keep them.
      this.queued = pending.changes;
      this.update({ status: "conflict", waiting: this.queued.length, message: "This audit changed on another device." });
      return pending.changes;
    }
    this.queued = pending.changes;
    this.update({ status: "waiting", waiting: this.queued.length });
    this.schedule(0);
    return pending.changes;
  }

  get current(): QueueState {
    return this.state;
  }

  subscribe(listener: (s: QueueState) => void): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  /** True while anything waits, for the leave warning (FR-005-14). */
  get hasWaiting(): boolean {
    return this.queued.length > 0 || this.inFlight !== null;
  }

  add(change: Change): void {
    if (this.stopped) return;
    this.queued = merge(this.queued, change);
    void this.persist();
    if (this.state.status === "conflict") {
      this.update({ waiting: this.waitingCount() });
      return;
    }
    this.update({ status: this.isOnline() ? "waiting" : "offline", waiting: this.waitingCount() });
    this.schedule(this.debounceMs);
  }

  /** Send now, for example when the connection returns or the user asks to try again. */
  flush(): void {
    if (this.stopped || this.state.status === "conflict") return;
    this.attempt = 0;
    this.schedule(0);
  }

  /** After a conflict the user reloads; the waiting changes are dropped from the device. */
  async discard(): Promise<void> {
    this.queued = [];
    this.inFlight = null;
    await this.store.clear(this.auditId);
  }

  /** Sends what waits now; resolves once saved, or with the failure that stopped it. */
  settle(): Promise<QueueState> {
    if (!this.hasWaiting || this.state.status === "conflict") return Promise.resolve(this.state);
    return new Promise((resolve) => {
      const off = this.subscribe((s) => {
        if (s.status === "saved" || s.status === "conflict" || s.status === "offline" || s.status === "error") {
          off();
          resolve(s);
        }
      });
      this.flush();
    });
  }

  dispose(): void {
    this.stopped = true;
    if (this.timer !== null) this.clearTimer(this.timer);
    this.timer = null;
    this.listeners.clear();
  }

  private waitingCount(): number {
    return this.queued.length + (this.inFlight?.length ?? 0);
  }

  private update(patch: Partial<QueueState>): void {
    this.state = { ...this.state, ...patch };
    for (const l of this.listeners) l(this.state);
  }

  private async persist(): Promise<void> {
    let all = this.inFlight ? [...this.inFlight] : [];
    for (const c of this.queued) all = merge(all, c);
    if (all.length === 0) await this.store.clear(this.auditId);
    else await this.store.save(this.auditId, { baseRevision: this.state.revision, changes: all });
  }

  private schedule(ms: number): void {
    if (this.timer !== null) this.clearTimer(this.timer);
    this.timer = this.setTimer(() => {
      this.timer = null;
      void this.run();
    }, ms);
  }

  private async run(): Promise<void> {
    if (this.stopped || this.inFlight || this.queued.length === 0) return;
    if (!this.isOnline()) {
      this.update({ status: "offline" });
      this.retryLater();
      return;
    }
    this.inFlight = this.queued.slice(0, 200);
    this.queued = this.queued.slice(200);
    this.update({ status: "saving" });
    try {
      const result = await this.send(this.state.revision, this.inFlight);
      if (this.stopped) return;
      this.inFlight = null;
      this.attempt = 0;
      this.state = { ...this.state, revision: result.revision };
      await this.persist();
      if (this.queued.length) {
        this.update({ status: "waiting", waiting: this.waitingCount() });
        this.schedule(0);
      } else {
        this.update({ status: "saved", waiting: 0, message: undefined });
      }
    } catch (err) {
      if (this.stopped) return;
      // Put the batch back in front, keeping anything newer on top of it.
      let back = this.inFlight ?? [];
      for (const c of this.queued) back = merge(back, c);
      this.queued = back;
      this.inFlight = null;
      const failure = toFailure(err);
      if (failure.kind === "stale") {
        this.update({ status: "conflict", waiting: this.waitingCount(), message: "This audit changed on another device or tab." });
        return;
      }
      if (failure.kind === "offline") this.update({ status: "offline", waiting: this.waitingCount() });
      else this.update({ status: "error", waiting: this.waitingCount(), message: failure.message });
      this.retryLater();
    }
  }

  private retryLater(): void {
    const delay = this.delays[Math.min(this.attempt, this.delays.length - 1)] ?? 30000;
    this.attempt += 1;
    this.schedule(delay);
  }
}

/** A thrown send error turned into what the queue does next. */
export function toFailure(err: unknown): SendFailure {
  if (err && typeof err === "object" && "kind" in err) return err as SendFailure;
  return { kind: "error", message: err instanceof Error ? err.message : "Could not save" };
}

/** In-memory store, for tests and when IndexedDB is not available. */
export class MemoryStore implements PendingStore {
  readonly items = new Map<string, Pending>();
  async load(auditId: string): Promise<Pending | null> {
    const found = this.items.get(auditId);
    return found ? structuredClone(found) : null;
  }
  async save(auditId: string, pending: Pending): Promise<void> {
    this.items.set(auditId, structuredClone(pending));
  }
  async clear(auditId: string): Promise<void> {
    this.items.delete(auditId);
  }
}
