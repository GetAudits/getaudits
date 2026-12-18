/* global process, console */
// Fails when a built host contains the fake sign-in (risk R11). Usage: node check-no-fake-auth.mjs <dist>
// With VITE_AUTH=fake set, the check is skipped: that build is meant for local runs and tests.
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const MARKER = "getaudits-fake-auth";

export function findFakeAuth(dir) {
  const hits = [];
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) hits.push(...findFakeAuth(path));
    else if (/\.(js|mjs|css|html)$/.test(name) && readFileSync(path, "utf8").includes(MARKER)) hits.push(path);
  }
  return hits;
}

function main() {
  const dist = process.argv[2] ?? "dist";
  if (process.env.VITE_AUTH === "fake") {
    console.log("check-no-fake-auth: skipped for a VITE_AUTH=fake build (local and test only)");
    return;
  }
  const hits = findFakeAuth(dist);
  if (hits.length > 0) {
    console.error(`check-no-fake-auth: fake sign-in found in a production build:\n  ${hits.join("\n  ")}`);
    process.exit(1);
  }
  console.log("check-no-fake-auth: no fake sign-in in the build");
}

// Run only when called as a script, not when a test imports findFakeAuth.
if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) main();
