import { beforeEach, describe, expect, it, vi } from "vitest";
import { ManifestError, fetchRemotesManifest } from "../src/remotes/manifest";
import { MANIFEST, json } from "./fixtures";

const runtime = vi.hoisted(() => ({ registerRemotes: vi.fn(), loadRemote: vi.fn() }));
vi.mock("@module-federation/runtime", () => runtime);

const { federationLoader } = await import("../src/remotes/loader");

describe("fetchRemotesManifest", () => {
  it("fetches without the browser cache and returns a valid manifest", async () => {
    const fetchImpl = vi.fn(async () => json(MANIFEST));
    expect(await fetchRemotesManifest(fetchImpl)).toEqual(MANIFEST);
    expect(fetchImpl).toHaveBeenCalledWith("/remotes.json", { cache: "no-store" });
  });

  it("refuses an invalid manifest with the validator's problems", async () => {
    const bad = { schema: 1, remotes: [{ ...MANIFEST.remotes[0], entry: undefined }] };
    const error = await fetchRemotesManifest(vi.fn(async () => json(bad))).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ManifestError);
    expect((error as ManifestError).problems).toEqual(["remotes[0].entry is required"]);
  });

  it("reports an HTTP failure and a non-JSON body", async () => {
    await expect(fetchRemotesManifest(vi.fn(async () => new Response("", { status: 503 })))).rejects.toThrow(/503/);
    await expect(fetchRemotesManifest(vi.fn(async () => new Response("<html>")))).rejects.toThrow(/JSON/);
  });
});

describe("federationLoader", () => {
  beforeEach(() => {
    runtime.registerRemotes.mockReset();
    runtime.loadRemote.mockReset();
  });

  it("registers every remote by name and entry, with force so a new version replaces the old", () => {
    federationLoader.register(MANIFEST.remotes);
    expect(runtime.registerRemotes).toHaveBeenCalledWith(
      [
        { name: "configuration", entry: MANIFEST.remotes[0]!.entry },
        { name: "reports", entry: MANIFEST.remotes[1]!.entry },
      ],
      { force: true },
    );
  });

  it("loads the remote's ./App", async () => {
    const App = () => null;
    runtime.loadRemote.mockResolvedValueOnce({ default: App });
    expect((await federationLoader.load("configuration")).default).toBe(App);
    expect(runtime.loadRemote).toHaveBeenCalledWith("configuration/App");
  });

  it("refuses a remote that exposes no App component", async () => {
    runtime.loadRemote.mockResolvedValueOnce(null);
    await expect(federationLoader.load("configuration")).rejects.toThrow(/did not provide an App/);
  });

  it("loads another exposed module by name, and refuses one without a default export", async () => {
    const Widget = () => null;
    runtime.loadRemote.mockResolvedValueOnce({ default: Widget });
    expect(await federationLoader.loadExposed("actions", "RaiseAction")).toEqual({ default: Widget });
    expect(runtime.loadRemote).toHaveBeenCalledWith("actions/RaiseAction");
    runtime.loadRemote.mockResolvedValueOnce({});
    await expect(federationLoader.loadExposed("actions", "RaiseAction")).rejects.toThrow(/did not provide RaiseAction/);
  });
});
