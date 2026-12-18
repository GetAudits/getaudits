import { expect, test, type Page } from "@playwright/test";
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { CDN_DIR, HOST_DIR, REPO } from "../stack/config.mjs";
import { signIn, USERS } from "./helpers";

// AC-001-04: rolling a remote back is a manifest change only. After `rollback`, a reload serves
// the earlier version, the host files are unchanged, and a version that was never uploaded is
// refused.

const MANIFEST_TOOL = join(REPO, "web/tools/manifest/bin/manifest.mjs");

function manifestTool(...args: string[]) {
  const result = spawnSync(process.execPath, [MANIFEST_TOOL, ...args, "--store", CDN_DIR], { encoding: "utf8" });
  return { code: result.status, output: `${result.stdout}${result.stderr}` };
}

function hashTree(dir: string): Record<string, string> {
  const out: Record<string, string> = {};
  (function walk(d: string) {
    for (const name of readdirSync(d)) {
      const path = join(d, name);
      if (statSync(path).isDirectory()) walk(path);
      else out[path.slice(dir.length)] = createHash("sha256").update(readFileSync(path)).digest("hex");
    }
  })(dir);
  return out;
}

function versionsRequested(page: Page): Set<string> {
  const seen = new Set<string>();
  page.on("request", (r) => {
    const m = r.url().match(/\/remotes\/configuration\/(\d+\.\d+\.\d+)\//);
    if (m) seen.add(m[1]!);
  });
  return seen;
}

test.afterAll(() => {
  manifestTool("set-version", "configuration", "1.0.0");
});

test("rollback serves the earlier version on reload, without touching host files", async ({ page }) => {
  expect(manifestTool("set-version", "configuration", "2.0.0").code).toBe(0);
  const hostBefore = hashTree(HOST_DIR);

  const seen = versionsRequested(page);
  await signIn(page, USERS.admin);
  await page.goto("/configuration/companies");
  await expect(page.getByRole("heading", { name: "Companies" })).toBeVisible();
  expect([...seen]).toEqual(["2.0.0"]);

  const rolled = manifestTool("rollback", "configuration", "1.0.0");
  expect(rolled.output).toContain("configuration: 2.0.0 -> 1.0.0");
  expect(rolled.code).toBe(0);

  seen.clear();
  await page.reload();
  await expect(page.getByRole("heading", { name: "Companies" })).toBeVisible();
  expect([...seen]).toEqual(["1.0.0"]);
  expect(hashTree(HOST_DIR)).toEqual(hostBefore);
});

test("rollback to a version that was never uploaded is refused and changes nothing", () => {
  const before = readFileSync(join(CDN_DIR, "remotes.json"), "utf8");
  const refused = manifestTool("rollback", "configuration", "0.9.0");
  expect(refused.code).toBe(1);
  expect(refused.output).toContain("has no assets");
  expect(readFileSync(join(CDN_DIR, "remotes.json"), "utf8")).toBe(before);
});
