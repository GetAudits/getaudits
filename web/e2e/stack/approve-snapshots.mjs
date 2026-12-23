/* global process, console */
// 014 T4: approves visual snapshots after a person has looked at them. Two kinds come out of a
// visual spec run on Linux (CI):
// - a screen with no approved snapshot yet leaves its shot in test-results/unapproved/<name>.png
//   (the visual-unapproved artifact);
// - a screen that no longer matches its approved snapshot fails and leaves <name>-actual.png in
//   its test folder (the e2e-results artifact).
// This copies both into tests/__screenshots__/visual.spec.ts/<name>.png, where the next run
// compares against them. Point it at a downloaded artifact folder or at test-results.
//
//   node stack/approve-snapshots.mjs [folder]   (default: test-results)
import { copyFileSync, existsSync, mkdirSync, readdirSync, statSync } from "node:fs";
import { basename, join, resolve, sep } from "node:path";

const root = resolve(process.argv[2] ?? "test-results");
const target = resolve("tests/__screenshots__/visual.spec.ts");

function* files(dir) {
  for (const entry of readdirSync(dir)) {
    const path = join(dir, entry);
    if (statSync(path).isDirectory()) yield* files(path);
    else if (entry.endsWith(".png")) yield path;
  }
}

/** The approved name for a shot, or null for files that are not shots to approve. */
function approvedName(file) {
  const name = basename(file);
  if (name.endsWith("-actual.png")) return name.replace(/-actual\.png$/, ".png");
  if (name.endsWith("-expected.png") || name.endsWith("-diff.png")) return null;
  // A new screen's shot sits in an "unapproved" folder (or is the artifact's own top level).
  const parent = file.split(sep).slice(-2, -1)[0];
  return parent === "unapproved" || file.startsWith(root + sep + name) ? name : null;
}

if (!existsSync(root)) {
  console.error(`no folder ${root}`);
  process.exit(1);
}
mkdirSync(target, { recursive: true });
let count = 0;
for (const file of files(root)) {
  const name = approvedName(file);
  if (!name) continue;
  copyFileSync(file, join(target, name));
  console.log(`approved ${name}`);
  count += 1;
}
console.log(count ? `${count} snapshot(s) approved into ${target}` : `no shots to approve under ${root}`);
