/* global process */
// Proves the production build holds no fake sign-in (risk R11), and that the check would notice
// if it did, by building the host twice: as production and with VITE_AUTH=fake.
import { execFileSync } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { afterAll, describe, expect, it } from "vitest";
import { findFakeAuth } from "../scripts/check-no-fake-auth.mjs";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const vite = join(root, "node_modules", "vite", "bin", "vite.js");
const out = mkdtempSync(join(tmpdir(), "ga-host-build-"));

function build(name, env) {
  const dir = join(out, name);
  const childEnv = { ...process.env, ...env };
  if (!env.VITE_AUTH) delete childEnv.VITE_AUTH;
  execFileSync(process.execPath, [vite, "build", "--outDir", dir, "--emptyOutDir", "--logLevel", "error"], {
    cwd: root,
    env: childEnv,
    stdio: "pipe",
  });
  return dir;
}

afterAll(() => rmSync(out, { recursive: true, force: true }));

describe("production build", () => {
  it("contains no fake sign-in", () => {
    expect(findFakeAuth(build("prod", {}))).toEqual([]);
  }, 120_000);

  it("the check finds the fake sign-in in a VITE_AUTH=fake build", () => {
    expect(findFakeAuth(build("fake", { VITE_AUTH: "fake" })).length).toBeGreaterThan(0);
  }, 120_000);
});
