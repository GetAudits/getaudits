import { describe, expect, it } from "vitest";
import { FsStore } from "../src/fsStore";
import { HISTORY_ATTEMPTS, setVersion } from "../src/operations";
import { ConflictError, HISTORY_KEY, type ObjectStore } from "../src/store";
import { memoryFs, releaseFiles, testHash } from "./memoryFs";

const ROOT = "/bucket";
const NOW = () => new Date("2026-12-22T10:00:00Z");

/** A store whose first `losses` history writes lose the race to another deploy's append. */
function racingHistory(losses: number) {
  const fs = memoryFs(
    releaseFiles(ROOT, { configuration: "1.0.0" }, [
      ["configuration", "1.0.0"],
      ["configuration", "2.0.0"],
    ]),
  );
  const store = new FsStore(ROOT, fs, testHash);
  let lost = 0;
  const racing: ObjectStore = {
    description: store.description,
    exists: (key) => store.exists(key),
    get: (key) => store.get(key),
    put: async (key, text, options) => {
      if (key === HISTORY_KEY && lost < losses) {
        lost += 1;
        const other = { name: "reports", from: "1.0.0", to: `1.${lost}.0`, at: NOW().toISOString() };
        const stored = await store.get(HISTORY_KEY);
        const list = stored ? (JSON.parse(stored.text) as unknown[]) : [];
        await store.put(HISTORY_KEY, JSON.stringify([...list, other]), { ifMatch: stored ? stored.etag : null });
        throw new ConflictError(`${key} changed`);
      }
      return store.put(key, text, options);
    },
  };
  const history = () => JSON.parse(fs.files.get(`${ROOT}/${HISTORY_KEY}`) ?? "[]") as { name: string }[];
  return { racing, history };
}

describe("history appends under parallel deploys", () => {
  it("re-reads and keeps both entries when another deploy appended first", async () => {
    const { racing, history } = racingHistory(3);
    const change = await setVersion(racing, "configuration", "2.0.0", NOW);
    expect(change.historyWarning).toBeUndefined();
    expect(history().map((e) => e.name)).toEqual(["reports", "reports", "reports", "configuration"]);
  });

  it("warns, without failing the deploy, when every attempt loses", async () => {
    const { racing, history } = racingHistory(HISTORY_ATTEMPTS);
    const change = await setVersion(racing, "configuration", "2.0.0", NOW);
    expect(change.written).toBe(true);
    expect(change.historyWarning).toMatch(/was not/);
    expect(history().some((e) => e.name === "configuration")).toBe(false);
  });
});
