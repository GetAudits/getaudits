#!/usr/bin/env node
/* global process, console */
// Node entry for the manifest tool: wires Node's file system and SHA-256 into the bundled
// logic (build first: pnpm --filter @getaudits/manifest build). No S3 client here; the deploy
// pipeline supplies one (T26).
import { createHash } from "node:crypto";
import { mkdir, readFile, rename, writeFile } from "node:fs/promises";
import { run } from "../dist/index.js";

const code = await run(process.argv.slice(2), {
  fs: { readFile, writeFile, rename, mkdir },
  hash: (text) => createHash("sha256").update(text).digest("hex"),
  out: (line) => console.log(line),
  err: (line) => console.error(line),
});
process.exitCode = code;
