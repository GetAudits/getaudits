import { describe, expect, it } from "vitest";
import { remotesManifestSchema, validateRemotesManifest } from "../src";

const good = {
  schema: 1,
  remotes: [
    {
      name: "configuration",
      version: "1.0.0",
      entry: "https://app.example.test/remotes/configuration/1.0.0/mf-manifest.json",
      label: "Configuration",
      path: "configuration",
      requires: { anyFeature: ["feat:companies", "feat:locations"], licences: ["FULL"] },
    },
  ],
};

function withRemote(patch: Record<string, unknown>, drop?: string) {
  const remote: Record<string, unknown> = { ...good.remotes[0], ...patch };
  if (drop) delete remote[drop];
  return { schema: 1, remotes: [remote] };
}

function errorsOf(data: unknown): string[] {
  const result = validateRemotesManifest(data);
  return result.ok ? [] : result.errors;
}

describe("validateRemotesManifest", () => {
  it("accepts the planned manifest and a local dev entry", () => {
    expect(validateRemotesManifest(good)).toEqual({ ok: true, manifest: good });
    expect(errorsOf(withRemote({ entry: "http://localhost:4174/mf-manifest.json" }))).toEqual([]);
    expect(errorsOf(withRemote({}, "requires"))).toEqual([]);
    expect(errorsOf({ schema: 1, remotes: [] })).toEqual([]);
  });

  it("rejects a missing entry", () => {
    expect(errorsOf(withRemote({}, "entry"))).toEqual(["remotes[0].entry is required"]);
  });

  it("rejects an unknown or missing schema", () => {
    expect(errorsOf({ ...good, schema: 2 })).toEqual(["schema 2 is unknown"]);
    expect(errorsOf({ remotes: [] })).toEqual(["schema is required"]);
  });

  it("rejects every field the JSON Schema requires when it is missing", () => {
    for (const field of remotesManifestSchema.properties.remotes.items.required) {
      expect(errorsOf(withRemote({}, field)), field).toContain(`remotes[0].${field} is required`);
    }
  });

  it("rejects bad values", () => {
    expect(errorsOf(withRemote({ entry: "http://evil.example/x.json" }))).toEqual([
      "remotes[0].entry must be an https URL (http only on localhost)",
    ]);
    expect(errorsOf(withRemote({ version: "latest" }))).toEqual(["remotes[0].version has a bad format"]);
    expect(errorsOf(withRemote({ name: "Config UI" }))).toEqual(["remotes[0].name has a bad format"]);
    expect(errorsOf(withRemote({ requires: { licences: ["ADMIN"] } }))).toEqual([
      "remotes[0].requires.licences must list FULL, LITE or GUEST",
    ]);
    expect(errorsOf(withRemote({ extra: true }))).toEqual(["remotes[0].extra is not allowed"]);
    expect(errorsOf({ ...good, extra: 1 })).toEqual(["extra is not allowed"]);
    expect(errorsOf(null)).toEqual(["manifest must be an object"]);
    expect(errorsOf({ schema: 1, remotes: {} })).toEqual(["remotes must be a list"]);
  });

  it("rejects duplicate names and paths", () => {
    const twice = { schema: 1, remotes: [good.remotes[0], good.remotes[0]] };
    expect(errorsOf(twice)).toEqual([
      'remote name "configuration" is listed twice',
      'remote path "configuration" is listed twice',
    ]);
  });

  it("schema and validator agree on the allowed fields", () => {
    const item = remotesManifestSchema.properties.remotes.items;
    expect(Object.keys(item.properties).sort()).toEqual(
      ["entry", "group", "icon", "label", "name", "pages", "path", "requires", "version"],
    );
    expect(item.additionalProperties).toBe(false);
    expect(remotesManifestSchema.additionalProperties).toBe(false);
  });
});

// 014 T5 (FR-014-04): optional menu group and icon; manifests without them stay valid.
describe("menu group and icon", () => {
  it("accepts a known group and an icon name, and their absence", () => {
    expect(errorsOf(withRemote({ group: "setup", icon: "settings" }))).toEqual([]);
    expect(errorsOf(withRemote({ group: "operate" }))).toEqual([]);
    expect(errorsOf(withRemote({ group: "insights", icon: "chart" }))).toEqual([]);
    expect(errorsOf(withRemote({}))).toEqual([]);
  });

  it("rejects an unknown group or a badly formed icon", () => {
    expect(errorsOf(withRemote({ group: "admin" }))).toEqual([
      "remotes[0].group must be operate, setup or insights",
    ]);
    expect(errorsOf(withRemote({ icon: "Bad Icon" }))).toEqual(["remotes[0].icon has a bad format"]);
  });

  it("describes both fields in the JSON Schema", () => {
    const props = remotesManifestSchema.properties.remotes.items.properties;
    expect(props.group).toEqual({ enum: ["operate", "setup", "insights"] });
    expect(props.icon).toEqual({ type: "string", pattern: "^[a-z][a-z0-9-]*$" });
  });
});

// 017 T1 (FR-017-01): a remote's pages for the side menu; manifests without them stay valid.
describe("pages", () => {
  const PAGES = [
    { path: "", label: "Home" },
    { path: "performance/auditors", label: "Performance analysis", anyAction: ["analytics:portal:full"] },
    { path: "billing", label: "Billing", ownerOnly: true },
  ];

  it("accepts a list of pages with optional actions and owner-only, and no list", () => {
    expect(errorsOf(withRemote({ pages: PAGES }))).toEqual([]);
    expect(errorsOf(withRemote({ pages: [] }))).toEqual([]);
  });

  it("rejects badly formed pages", () => {
    expect(errorsOf(withRemote({ pages: "home" }))).toEqual(["remotes[0].pages must be a list"]);
    expect(errorsOf(withRemote({ pages: [{ path: "Bad Path", label: "X" }] }))).toEqual([
      "remotes[0].pages[0].path has a bad format",
    ]);
    expect(errorsOf(withRemote({ pages: [{ path: "a" }] }))).toEqual(["remotes[0].pages[0].label must be text"]);
    expect(errorsOf(withRemote({ pages: [{ path: "a", label: "A", anyAction: [""] }] }))).toEqual([
      "remotes[0].pages[0].anyAction must be a list of actions",
    ]);
    expect(errorsOf(withRemote({ pages: [{ path: "a", label: "A", ownerOnly: "yes" }] }))).toEqual([
      "remotes[0].pages[0].ownerOnly must be true or false",
    ]);
    expect(errorsOf(withRemote({ pages: [{ path: "a", label: "A", extra: 1 }] }))).toEqual([
      "remotes[0].pages[0].extra is not allowed",
    ]);
    expect(errorsOf(withRemote({ pages: [{ path: "a", label: "A" }, { path: "a", label: "B" }] }))).toEqual([
      'remotes[0].pages path "a" is listed twice',
    ]);
  });

  it("describes pages in the JSON Schema", () => {
    const props = remotesManifestSchema.properties.remotes.items.properties;
    expect(props.pages.type).toBe("array");
    expect(Object.keys(props.pages.items.properties).sort()).toEqual(["anyAction", "label", "ownerOnly", "path"]);
    expect(props.pages.items.additionalProperties).toBe(false);
  });
});
