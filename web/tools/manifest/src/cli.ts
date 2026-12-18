import { FsStore, type FsLike, type Hasher } from "./fsStore";
import { ReleaseError, rollback, setVersion, verify, type Change } from "./operations";
import { S3Store, type S3Like } from "./s3Store";
import { ConflictError, type ObjectStore } from "./store";

export const USAGE = `Usage: getaudits-manifest <command> --store <folder | s3://bucket/prefix>

Commands:
  verify                         Check remotes.json and that every listed version is uploaded.
  set-version <remote> <version> Point one remote at an uploaded version (release or rollback).
  rollback <remote> [version]    Same as set-version; without a version, go back to the one
                                 before the current version, from remotes-history.json.

Exit codes: 0 done, 1 refused or invalid, 2 conflict (remotes.json changed meanwhile; run again).`;

export type CliDeps = {
  fs: FsLike;
  hash: Hasher;
  /** An S3 client; bin/manifest.mjs builds one from the AWS SDK for an s3:// store. */
  s3?: S3Like;
  out: (line: string) => void;
  err: (line: string) => void;
  now?: () => Date;
};

function openStore(spec: string, deps: CliDeps): ObjectStore {
  const s3 = spec.match(/^s3:\/\/([^/]+)\/?(.*)$/);
  if (s3) {
    if (!deps.s3) {
      throw new ReleaseError("The S3 store needs an S3 client, which bin/manifest.mjs loads from the AWS SDK. Use a folder locally.");
    }
    return new S3Store(deps.s3, s3[1]!, s3[2]);
  }
  return new FsStore(spec, deps.fs, deps.hash);
}

function parse(argv: string[]): { positional: string[]; store?: string } {
  const positional: string[] = [];
  let store: string | undefined;
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i]!;
    if (arg === "--store") store = argv[++i];
    else if (arg.startsWith("--store=")) store = arg.slice("--store=".length);
    else positional.push(arg);
  }
  return { positional, store };
}

function report(change: Change, deps: CliDeps): void {
  if (!change.written) {
    deps.out(`${change.name} already runs ${change.to}; nothing changed.`);
    return;
  }
  deps.out(`${change.name}: ${change.from} -> ${change.to}`);
  deps.out(`entry: ${change.entry}`);
  if (change.historyWarning) deps.err(`warning: ${change.historyWarning}`);
}

/** Runs one command and returns the exit code. */
export async function run(argv: string[], deps: CliDeps): Promise<number> {
  const { positional, store: spec } = parse(argv);
  const [command, name, version, ...extra] = positional;
  if (!command || command === "help" || command === "--help") {
    deps.out(USAGE);
    return command ? 0 : 1;
  }
  if (!spec) {
    deps.err("Missing --store.");
    deps.err(USAGE);
    return 1;
  }
  try {
    const store = openStore(spec, deps);
    if (command === "verify" && !name) {
      const result = await verify(store);
      if (result.ok) deps.out(`remotes.json in ${store.description} is valid and every version is uploaded.`);
      for (const problem of result.problems) deps.err(problem);
      return result.ok ? 0 : 1;
    }
    if (command === "set-version" && name && version && extra.length === 0) {
      report(await setVersion(store, name, version, deps.now), deps);
      return 0;
    }
    if (command === "rollback" && name && extra.length === 0) {
      report(await rollback(store, name, version, deps.now), deps);
      return 0;
    }
    deps.err(`Unknown command or wrong arguments: ${positional.join(" ")}`);
    deps.err(USAGE);
    return 1;
  } catch (err) {
    if (err instanceof ConflictError) {
      deps.err(err.message);
      return 2;
    }
    if (err instanceof ReleaseError) {
      deps.err(err.message);
      return 1;
    }
    throw err;
  }
}
