// 003 T16: the first release of a new remote adds its entry to remotes.json (the forms remote is
// the first module after configuration). Same safety rules as set-version.
import { describe, expect, it } from "vitest";
import { FsStore } from "../src/fsStore";
import { addRemote, ReleaseError } from "../src/operations";
import { ConflictError, type ObjectStore } from "../src/store";
import { memoryFs, releaseFiles, testHash } from "./memoryFs";

const ROOT = "/bucket";
const SITE = "https://site.example";
const NOW = () => new Date("2026-12-20T10:00:00Z");
const FORMS = { name: "forms", label: "Forms", path: "forms", requires: { anyFeature: ["feat:checklists"] } };

function setup(live: Record<string, string>, uploaded: [string, string][]) {
  const fs = memoryFs(releaseFiles(ROOT, live, uploaded));
  return { fs, store: new FsStore(ROOT, fs, testHash) };
}

function manifest(fs: ReturnType<typeof memoryFs>) {
  return JSON.parse(fs.files.get(`${ROOT}/remotes.json`)!) as {
    remotes: { name: string; version: string; entry: string; label: string }[];
  };
}

describe("addRemote", () => {
  it("appends the new remote with a versioned entry and keeps the others unchanged", async () => {
    const { fs, store } = setup({ configuration: "2.0.0" }, [["configuration", "2.0.0"], ["forms", "1.0.0"]]);
    const before = manifest(fs).remotes[0];
    const change = await addRemote(store, FORMS, "1.0.0", SITE, NOW);
    expect(change).toMatchObject({ name: "forms", from: "none", to: "1.0.0", written: true });
    const after = manifest(fs);
    expect(after.remotes[0]).toEqual(before);
    expect(after.remotes[1]).toEqual({
      ...FORMS,
      version: "1.0.0",
      entry: `${SITE}/remotes/forms/1.0.0/mf-manifest.json`,
    });
    const history = JSON.parse(fs.files.get(`${ROOT}/remotes-history.json`)!);
    expect(history).toEqual([{ name: "forms", from: "none", to: "1.0.0", at: "2026-12-20T10:00:00.000Z" }]);
  });

  it("puts the remote first when asked, so the host's home opens it (007 plan A18)", async () => {
    const { fs, store } = setup({ configuration: "2.0.0" }, [["configuration", "2.0.0"], ["analytics", "1.0.0"]]);
    const analytics = { name: "analytics", label: "Analytics", path: "analytics", requires: { anyFeature: ["feat:analytics"] } };
    await addRemote(store, analytics, "1.0.0", SITE, NOW, { first: true });
    expect(manifest(fs).remotes.map((r) => r.name)).toEqual(["analytics", "configuration"]);
  });

  it("creates remotes.json when there is none yet", async () => {
    const { fs, store } = setup({}, [["forms", "1.0.0"]]);
    fs.files.delete(`${ROOT}/remotes.json`);
    await addRemote(store, FORMS, "1.0.0", `${SITE}/`, NOW);
    expect(manifest(fs).remotes.map((r) => [r.name, r.entry])).toEqual([
      ["forms", `${SITE}/remotes/forms/1.0.0/mf-manifest.json`],
    ]);
  });

  it("changes nothing when the remote is already listed with the same details, at any version (set-version releases)", async () => {
    const { fs, store } = setup({ forms: "1.0.0" }, [["forms", "1.0.0"], ["forms", "1.1.0"]]);
    const before = fs.files.get(`${ROOT}/remotes.json`);
    // The same details as the listed entry; changed details are refreshed (next test).
    const listed = { ...FORMS, requires: { anyFeature: ["feat:forms"] } };
    expect(await addRemote(store, listed, "1.0.0", SITE, NOW)).toMatchObject({ written: false, from: "1.0.0", to: "1.0.0" });
    expect(await addRemote(store, listed, "1.1.0", SITE, NOW)).toMatchObject({ written: false, from: "1.0.0", to: "1.0.0" });
    expect(fs.files.get(`${ROOT}/remotes.json`)).toBe(before);
    expect(fs.files.has(`${ROOT}/remotes-history.json`)).toBe(false);
  });

  it("refreshes a listed remote's menu details from remote.json, keeping its version (#536)", async () => {
    const { fs, store } = setup({ forms: "1.0.0" }, [["forms", "1.0.0"], ["forms", "1.1.0"]]);
    const listed = manifest(fs).remotes[0]!;
    const withMenu = { ...FORMS, label: "Forms", group: "setup" as const, icon: "form" };
    const change = await addRemote(store, withMenu, "1.1.0", SITE, NOW);
    expect(change).toMatchObject({ name: "forms", from: "1.0.0", to: "1.0.0", written: true });
    expect(manifest(fs).remotes[0]).toEqual({ ...withMenu, version: listed.version, entry: listed.entry });
    // A version change is still set-version's job, so no history entry is written.
    expect(fs.files.has(`${ROOT}/remotes-history.json`)).toBe(false);
    // Run again with the same details: nothing to write.
    const before = fs.files.get(`${ROOT}/remotes.json`);
    expect(await addRemote(store, withMenu, "1.1.0", SITE, NOW)).toMatchObject({ written: false });
    expect(fs.files.get(`${ROOT}/remotes.json`)).toBe(before);
  });

  it("carries a remote's pages into the manifest (017 FR-017-01)", async () => {
    const { fs, store } = setup({ forms: "1.0.0" }, [["forms", "1.0.0"]]);
    const pages = [
      { path: "", label: "Template builder" },
      { path: "checklists", label: "Checklists", anyAction: ["checklist:portal:view"] },
    ];
    await addRemote(store, { ...FORMS, pages }, "1.0.0", SITE, NOW);
    expect((manifest(fs).remotes[0] as unknown as { pages: unknown }).pages).toEqual(pages);
  });

  it("refuses a version that was never uploaded, a bad version and a bad site address", async () => {
    const { fs, store } = setup({ configuration: "2.0.0" }, [["configuration", "2.0.0"]]);
    const before = fs.files.get(`${ROOT}/remotes.json`);
    await expect(addRemote(store, FORMS, "1.0.0", SITE, NOW)).rejects.toThrow(/has no assets/);
    await expect(addRemote(store, FORMS, "one", SITE, NOW)).rejects.toThrow(ReleaseError);
    await expect(addRemote(store, FORMS, "1.0.0", "not a url", NOW)).rejects.toThrow(/site address/);
    expect(fs.files.get(`${ROOT}/remotes.json`)).toBe(before);
  });

  it("refuses an entry the manifest schema rejects", async () => {
    const { store } = setup({ configuration: "2.0.0" }, [["configuration", "2.0.0"], ["forms", "1.0.0"]]);
    await expect(addRemote(store, { ...FORMS, label: "" }, "1.0.0", SITE, NOW)).rejects.toThrow(/invalid/);
  });

  it("writes conditionally: a manifest changed after the read is not overwritten", async () => {
    const { store } = setup({ configuration: "2.0.0" }, [["configuration", "2.0.0"], ["forms", "1.0.0"]]);
    const racing: ObjectStore = {
      description: store.description,
      get: (k) => store.get(k),
      exists: (k) => store.exists(k),
      put: async (key, text, options) => {
        if (key === "remotes.json") throw new ConflictError(key);
        return store.put(key, text, options);
      },
    };
    await expect(addRemote(racing, FORMS, "1.0.0", SITE, NOW)).rejects.toBeInstanceOf(ConflictError);
  });
});
