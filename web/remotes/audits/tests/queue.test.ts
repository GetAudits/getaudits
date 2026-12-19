import { describe, expect, it } from "vitest";
import { BACK_OFF, MemoryStore, merge, SaveQueue, type Change, type QueueOptions } from "../src/run/queue";

const AUDIT = "0000000000000000000000000000a001";

/** Timers the test runs by hand, so back-off and debounce are checked without waiting. */
function clock() {
  let next = 1;
  const timers = new Map<number, { fn: () => void; ms: number }>();
  return {
    options: (online: () => boolean = () => true): QueueOptions => ({
      debounceMs: 800,
      isOnline: online,
      setTimer: (fn, ms) => {
        const id = next++;
        timers.set(id, { fn, ms });
        return id;
      },
      clearTimer: (h) => timers.delete(h as number),
    }),
    /** Delays of the timers now waiting. */
    pending: () => [...timers.values()].map((t) => t.ms),
    /** Run every waiting timer once, then let the promises settle. */
    async tick() {
      const due = [...timers.entries()];
      timers.clear();
      for (const [, t] of due) t.fn();
      for (let i = 0; i < 10; i++) await Promise.resolve();
    },
  };
}

describe("merge", () => {
  it("keeps one change per question with the latest value and note", () => {
    let out: Change[] = [];
    out = merge(out, { questionId: "q1", value: 1 });
    out = merge(out, { questionId: "q1", note: "checked" });
    out = merge(out, { questionId: "q1", value: 2 });
    out = merge(out, { questionId: "q2", clear: true });
    expect(out).toEqual([
      { questionId: "q1", value: 2, note: "checked" },
      { questionId: "q2", clear: true },
    ]);
    expect(merge(out, { questionId: "q2", value: "x" })[1]).toEqual({ questionId: "q2", value: "x" });
    expect(merge(out, { questionId: "q1", clear: true })[0]).toEqual({ questionId: "q1", clear: true, note: "checked" });
  });
});

describe("save queue", () => {
  it("keeps changes on the device, sends one batch after the pause and clears the device", async () => {
    const store = new MemoryStore();
    const sent: { base: number; changes: Change[] }[] = [];
    const c = clock();
    const q = new SaveQueue(AUDIT, 4, async (base, changes) => (sent.push({ base, changes }), { revision: base + 1 }), store, c.options());
    q.add({ questionId: "q1", value: 1 });
    q.add({ questionId: "q1", value: 3 });
    q.add({ questionId: "q2", note: "door" });
    await Promise.resolve();
    expect((await store.load(AUDIT))?.changes).toHaveLength(2);
    expect(q.current).toMatchObject({ status: "waiting", waiting: 2 });
    expect(c.pending()).toEqual([800]);
    await c.tick();
    expect(sent).toEqual([{ base: 4, changes: [{ questionId: "q1", value: 3 }, { questionId: "q2", note: "door" }] }]);
    expect(q.current).toMatchObject({ status: "saved", waiting: 0, revision: 5 });
    expect(await store.load(AUDIT)).toBeNull();
  });

  it("waits offline with back-off and sends when the connection returns", async () => {
    let online = false;
    const sent: Change[][] = [];
    const c = clock();
    const q = new SaveQueue(AUDIT, 1, async (base, changes) => (sent.push(changes), { revision: base + 1 }), new MemoryStore(), c.options(() => online));
    q.add({ questionId: "q1", value: "yes" });
    expect(q.current.status).toBe("offline");
    await c.tick();
    expect(c.pending()).toEqual([BACK_OFF[0]]);
    await c.tick();
    expect(c.pending()).toEqual([BACK_OFF[1]]);
    expect(sent).toHaveLength(0);
    online = true;
    q.flush();
    await c.tick();
    expect(sent).toHaveLength(1);
    expect(q.current.status).toBe("saved");
  });

  it("treats a failed send as offline or error and tries again, keeping newer changes", async () => {
    const failures = [{ kind: "offline" }, { kind: "error", message: "Server down" }];
    const sent: Change[][] = [];
    const c = clock();
    const q = new SaveQueue(
      AUDIT,
      1,
      async (base, changes) => {
        const f = failures.shift();
        if (f) throw f;
        sent.push(changes);
        return { revision: base + 1 };
      },
      new MemoryStore(),
      c.options(),
    );
    q.add({ questionId: "q1", value: 1 });
    await c.tick();
    expect(q.current.status).toBe("offline");
    q.add({ questionId: "q1", value: 2 });
    await c.tick();
    expect(q.current).toMatchObject({ status: "error", message: "Server down" });
    await c.tick();
    expect(sent).toEqual([[{ questionId: "q1", value: 2 }]]);
    expect(q.current.status).toBe("saved");
  });

  it("stops on a stale revision and keeps the changes for the user to decide", async () => {
    const store = new MemoryStore();
    const c = clock();
    const q = new SaveQueue(AUDIT, 1, async () => Promise.reject({ kind: "stale", revision: 3 }), store, c.options());
    q.add({ questionId: "q1", value: 1 });
    await c.tick();
    expect(q.current).toMatchObject({ status: "conflict", waiting: 1 });
    q.flush();
    expect(c.pending()).toEqual([]);
    await q.discard();
    expect(await store.load(AUDIT)).toBeNull();
  });

  it("sends changes kept from an earlier visit, or reports a conflict when the audit moved on", async () => {
    const store = new MemoryStore();
    await store.save(AUDIT, { baseRevision: 2, changes: [{ questionId: "q9", value: 9 }] });
    const sent: Change[][] = [];
    const c = clock();
    const q = new SaveQueue(AUDIT, 2, async (base, changes) => (sent.push(changes), { revision: base + 1 }), store, c.options());
    expect(await q.restore()).toHaveLength(1);
    await c.tick();
    expect(sent).toEqual([[{ questionId: "q9", value: 9 }]]);

    await store.save(AUDIT, { baseRevision: 1, changes: [{ questionId: "q9", value: 10 }] });
    const moved = new SaveQueue(AUDIT, 5, async () => ({ revision: 6 }), store, c.options());
    await moved.restore();
    expect(moved.current.status).toBe("conflict");
  });

  it("sends at most 200 changes in one batch", async () => {
    const sizes: number[] = [];
    const c = clock();
    const q = new SaveQueue(AUDIT, 1, async (base, changes) => (sizes.push(changes.length), { revision: base + 1 }), new MemoryStore(), c.options());
    for (let i = 0; i < 250; i++) q.add({ questionId: `q${i}`, value: i });
    await c.tick();
    await c.tick();
    expect(sizes).toEqual([200, 50]);
    expect(q.hasWaiting).toBe(false);
  });
});
