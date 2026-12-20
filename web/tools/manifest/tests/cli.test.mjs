// The CLI against a real temporary folder, with Node's fs and SHA-256 as bin/manifest.mjs wires them.
import { createHash } from "node:crypto";
import { mkdir, mkdtemp, readFile, rename, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { run } from "../src/cli.ts";
import { manifestText } from "./memoryFs.ts";

let root;
let out;
let err;

function deps(extra = {}) {
  return {
    fs: { readFile, writeFile, rename, mkdir },
    hash: (text) => createHash("sha256").update(text).digest("hex"),
    out: (line) => out.push(line),
    err: (line) => err.push(line),
    now: () => new Date("2026-12-18T10:00:00Z"),
    ...extra,
  };
}

async function upload(name, version) {
  const dir = join(root, "remotes", name, version);
  await mkdir(dir, { recursive: true });
  await writeFile(join(dir, "mf-manifest.json"), JSON.stringify({ name, version }), "utf8");
}

beforeEach(async () => {
  root = await mkdtemp(join(tmpdir(), "ga-manifest-"));
  out = [];
  err = [];
  await writeFile(join(root, "remotes.json"), manifestText({ configuration: "2.0.0" }), "utf8");
  await upload("configuration", "1.0.0");
  await upload("configuration", "2.0.0");
});

afterEach(async () => {
  await rm(root, { recursive: true, force: true });
});

describe("getaudits-manifest CLI", () => {
  it("verify, set-version and rollback against a folder", async () => {
    expect(await run(["verify", "--store", root], deps())).toBe(0);
    expect(await run(["rollback", "configuration", "1.0.0", `--store=${root}`], deps())).toBe(0);
    expect(out).toContain("configuration: 2.0.0 -> 1.0.0");
    const written = JSON.parse(await readFile(join(root, "remotes.json"), "utf8"));
    expect(written.remotes[0].version).toBe("1.0.0");
    expect(await run(["rollback", "configuration", "--store", root], deps())).toBe(0);
    expect(out).toContain("configuration: 1.0.0 -> 2.0.0");
  });

  it("exits 1 and changes nothing for a version that was never uploaded", async () => {
    const before = await readFile(join(root, "remotes.json"), "utf8");
    expect(await run(["set-version", "configuration", "3.0.0", "--store", root], deps())).toBe(1);
    expect(err.join("\n")).toMatch(/has no assets/);
    expect(await readFile(join(root, "remotes.json"), "utf8")).toBe(before);
  });

  it("exits 1 for missing --store, unknown commands and an S3 store without a client", async () => {
    expect(await run(["verify"], deps())).toBe(1);
    expect(await run(["publish", "--store", root], deps())).toBe(1);
    expect(await run(["verify", "--store", "s3://bucket/web"], deps())).toBe(1);
    expect(err.join("\n")).toMatch(/S3 store needs an S3 client/);
  });

  it("add-remote adds a new remote from its remote.json (003 T16)", async () => {
    await upload("forms", "1.0.0");
    const file = join(root, "forms-remote.json");
    await writeFile(
      file,
      JSON.stringify({ name: "forms", label: "Forms", path: "forms", requires: { anyFeature: ["feat:checklists"] } }),
      "utf8",
    );
    const args = ["add-remote", file, "1.0.0", "--site", "https://site.example", "--store", root];
    expect(await run(args, deps())).toBe(0);
    expect(out).toContain("forms: none -> 1.0.0");
    const written = JSON.parse(await readFile(join(root, "remotes.json"), "utf8"));
    expect(written.remotes.map((r) => r.name)).toEqual(["configuration", "forms"]);
    // Without --site, or with an unreadable remote.json, it refuses.
    expect(await run(["add-remote", file, "1.0.0", "--store", root], deps())).toBe(1);
    expect(await run(["add-remote", join(root, "missing.json"), "1.0.0", "--site", "https://site.example", "--store", root], deps())).toBe(1);
    expect(err.join("\n")).toMatch(/--site/);
  });

  it("add-remote --first lists the new remote first (007 plan A18)", async () => {
    await upload("analytics", "1.0.0");
    const file = join(root, "analytics-remote.json");
    await writeFile(
      file,
      JSON.stringify({ name: "analytics", label: "Analytics", path: "analytics", requires: { anyFeature: ["feat:analytics"] } }),
      "utf8",
    );
    const args = ["add-remote", file, "1.0.0", "--first", "--site", "https://site.example", "--store", root];
    expect(await run(args, deps())).toBe(0);
    const written = JSON.parse(await readFile(join(root, "remotes.json"), "utf8"));
    expect(written.remotes.map((r) => r.name)).toEqual(["analytics", "configuration"]);
  });

  it("prints usage for help", async () => {
    expect(await run(["--help"], deps())).toBe(0);
    expect(out[0]).toMatch(/^Usage: getaudits-manifest/);
  });
});
