#!/usr/bin/env node
/* global process, console */
// Node entry for the manifest tool: wires Node's file system and SHA-256 into the bundled
// logic (build first: pnpm --filter @getaudits/manifest build). For an s3:// store it loads the
// AWS SDK (credentials and region from the environment, as the deploy pipeline sets them).
import { createHash } from "node:crypto";
import { mkdir, readFile, rename, writeFile } from "node:fs/promises";
import { fromAwsSdk, run } from "../dist/index.js";

const argv = process.argv.slice(2);

async function s3Client() {
  const usesS3 = argv.some((arg, i) => arg.startsWith("--store=s3://") || (arg === "--store" && argv[i + 1]?.startsWith("s3://")));
  if (!usesS3) return undefined;
  const { S3Client, GetObjectCommand, PutObjectCommand, HeadObjectCommand } = await import("@aws-sdk/client-s3");
  return fromAwsSdk({ client: new S3Client({}), GetObjectCommand, PutObjectCommand, HeadObjectCommand });
}

const code = await run(argv, {
  fs: { readFile, writeFile, rename, mkdir },
  hash: (text) => createHash("sha256").update(text).digest("hex"),
  s3: await s3Client(),
  out: (line) => console.log(line),
  err: (line) => console.error(line),
});
process.exitCode = code;
