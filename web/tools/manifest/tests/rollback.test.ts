import { describe, expect, it } from "vitest";
import { FsStore } from "../src/fsStore";
import { ReleaseError, rollback, setVersion, verify } from "../src/operations";
import { ConflictError, type ObjectStore } from "../src/store";
import { entry, memoryFs, releaseFiles, testHash } from "./memoryFs";

const ROOT = "/bucket";
const NOW = () => new Date("2026-12-18T10:00:00Z");

function setup(live: Record<string, string>, uploaded: [string, string][]) {
  const fs = memoryFs(releaseFiles(ROOT, live, uploaded));
  const store = new FsStore(ROOT, fs, testHash);
  return { fs, store };
}

function manifest(fs: ReturnType<typeof memoryFs>) {
  return JSON.parse(fs.files.get(`${ROOT}/remotes.json`)!) as {
    remotes: { name: string; version: string; entry: string }[];
  };
}

/** Hash of every file except the manifest and its history: host files and remote assets. */
function otherFiles(fs: ReturnType<typeof memoryFs>): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [path, text] of fs.files) {
    if (path.endsWith("/remotes.json") || path.endsWith("/remotes-history.json")) continue;
    out[path] = testHash(text);
  }
  return out;
}

describe("rollback (FR-001-18, AC-001-04)", () => {
  const live = { configuration: "2.0.0", reports: "1.4.0" };
  const uploaded: [string, string][] = [
    ["configuration", "1.0.0"],
    ["configuration", "2.0.0"],
    ["reports", "1.4.0"],
  ];

  it("changes only that remote's version and entry; host files and other remotes are unchanged", async () => {
    const { fs, store } = setup(live, uploaded);
    const before = manifest(fs);
    const filesBefore = otherFiles(fs);

    const change = await rollback(store, "configuration", "1.0.0", NOW);

    expect(change).toMatchObject({ name: "configuration", from: "2.0.0", to: "1.0.0", written: true });
    const after = manifest(fs);
    expect(after.remotes[0]).toEqual({ ...before.remotes[0], version: "1.0.0", entry: entry("configuration", "1.0.0") });
    expect(after.remotes[1]).toEqual(before.remotes[1]);
    expect(otherFiles(fs)).toEqual(filesBefore);
  });

  it("refuses a version that was never uploaded and changes nothing", async () => {
    const { fs, store } = setup(live, uploaded);
    const text = fs.files.get(`${ROOT}/remotes.json`);
    await expect(rollback(store, "configuration", "0.9.0", NOW)).rejects.toThrow(
      /configuration 0\.9\.0 has no assets at remotes\/configuration\/0\.9\.0\/mf-manifest\.json/,
    );
    expect(fs.files.get(`${ROOT}/remotes.json`)).toBe(text);
    expect(fs.files.has(`${ROOT}/remotes-history.json`)).toBe(false);
  });

  it("without a version, goes back to the version recorded before the current one", async () => {
    const { fs, store } = setup({ configuration: "1.0.0" }, [
      ["configuration", "1.0.0"],
      ["configuration", "2.0.0"],
    ]);
    await setVersion(store, "configuration", "2.0.0", NOW);
    const change = await rollback(store, "configuration", undefined, NOW);
    expect(change).toMatchObject({ from: "2.0.0", to: "1.0.0", written: true });
    expect(manifest(fs).remotes[0]!.version).toBe("1.0.0");
    expect(JSON.parse(fs.files.get(`${ROOT}/remotes-history.json`)!)).toEqual([
      { name: "configuration", from: "1.0.0", to: "2.0.0", at: "2026-12-18T10:00:00.000Z" },
      { name: "configuration", from: "2.0.0", to: "1.0.0", at: "2026-12-18T10:00:00.000Z" },
    ]);
  });

  it("without a version and no history, asks for the version", async () => {
    const { store } = setup(live, uploaded);
    await expect(rollback(store, "configuration", undefined, NOW)).rejects.toThrow(/name the version/);
  });

  it("uses a conditional write: a change made after the read is not overwritten", async () => {
    const { fs, store } = setup(live, uploaded);
    // A store whose manifest changes between this tool's read and its write.
    const racing: ObjectStore = {
      description: store.description,
      exists: (key) => store.exists(key),
      put: (key, text, options) => store.put(key, text, options),
      async get(key) {
        const found = await store.get(key);
        if (key === "remotes.json") {
          fs.files.set(`${ROOT}/remotes.json`, fs.files.get(`${ROOT}/remotes.json`)!.replace("1.4.0", "1.5.0"));
        }
        return found;
      },
    };
    await expect(rollback(racing, "configuration", "1.0.0", NOW)).rejects.toBeInstanceOf(ConflictError);
    expect(manifest(fs).remotes[0]!.version).toBe("2.0.0");
    expect(manifest(fs).remotes[1]!.version).toBe("1.5.0");
  });

  it("is a no-op when the remote already runs that version", async () => {
    const { fs, store } = setup(live, uploaded);
    const text = fs.files.get(`${ROOT}/remotes.json`);
    expect(await setVersion(store, "configuration", "2.0.0", NOW)).toMatchObject({ written: false });
    expect(fs.files.get(`${ROOT}/remotes.json`)).toBe(text);
  });

  it("refuses unknown remotes, bad versions and an invalid manifest", async () => {
    const { fs, store } = setup(live, uploaded);
    await expect(setVersion(store, "billing", "1.0.0")).rejects.toThrow(/No remote named "billing".*configuration, reports/);
    await expect(setVersion(store, "configuration", "latest")).rejects.toBeInstanceOf(ReleaseError);
    fs.files.set(`${ROOT}/remotes.json`, JSON.stringify({ schema: 2, remotes: [] }));
    await expect(setVersion(store, "configuration", "1.0.0")).rejects.toThrow(/remotes\.json is invalid/);
  });

  it("refuses an entry URL that is not a versioned path", async () => {
    const { fs, store } = setup(live, uploaded);
    fs.files.set(
      `${ROOT}/remotes.json`,
      fs.files.get(`${ROOT}/remotes.json`)!.replace(entry("configuration", "2.0.0"), "https://cdn.example.test/configuration.json"),
    );
    await expect(setVersion(store, "configuration", "1.0.0")).rejects.toThrow(/cannot change its version safely/);
  });
});

describe("verify", () => {
  it("passes when every listed version is uploaded", async () => {
    const { store } = setup({ configuration: "1.0.0" }, [["configuration", "1.0.0"]]);
    expect(await verify(store)).toEqual({ ok: true, problems: [] });
  });

  it("reports missing assets and entries that do not match their version", async () => {
    const { fs, store } = setup({ configuration: "1.0.0", reports: "2.0.0" }, [["configuration", "1.0.0"]]);
    fs.files.set(
      `${ROOT}/remotes.json`,
      fs.files.get(`${ROOT}/remotes.json`)!.replace(entry("configuration", "1.0.0"), entry("configuration", "0.1.0")),
    );
    const result = await verify(store);
    expect(result.ok).toBe(false);
    expect(result.problems).toEqual([
      `configuration: entry ${entry("configuration", "0.1.0")} does not end with /remotes/configuration/1.0.0/mf-manifest.json.`,
      "reports 2.0.0: assets not found at remotes/reports/2.0.0/mf-manifest.json.",
    ]);
  });

  it("reports a missing or broken manifest", async () => {
    const { fs, store } = setup({ configuration: "1.0.0" }, []);
    fs.files.set(`${ROOT}/remotes.json`, "{not json");
    expect((await verify(store)).problems).toEqual(["remotes.json is not valid JSON; fix it before releasing."]);
    fs.files.delete(`${ROOT}/remotes.json`);
    expect((await verify(store)).problems[0]).toMatch(/No remotes\.json in folder \/bucket/);
  });
});
