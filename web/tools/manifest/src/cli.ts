import { FsStore, type FsLike, type Hasher } from "./fsStore";
import { addRemote, ReleaseError, rollback, setVersion, verify, type Change, type RemoteDefinition } from "./operations";
import { S3Store, type S3Like } from "./s3Store";
import { ConflictError, type ObjectStore } from "./store";

/** How often a change is tried when remotes.json keeps changing under it. */
export const CONFLICT_ATTEMPTS = 8;

export const USAGE = `Usage: getaudits-manifest <command> --store <folder | s3://bucket/prefix>

Commands:
  verify                         Check remotes.json and that every listed version is uploaded.
  set-version <remote> <version> Point one remote at an uploaded version (release or rollback).
  rollback <remote> [version]    Same as set-version; without a version, go back to the one
                                 before the current version, from remotes-history.json.
  add-remote <remote.json> <version> --site <url> [--first]
                                 First release of a remote: add its entry, served from
                                 <url>/remotes/<name>/<version>/. A remote already listed
                                 keeps its version (release it with set-version); its
                                 label, path, requires, group and icon follow remote.json. --first
                                 lists it first, so the host's home opens it.

A change that finds remotes.json changed meanwhile (another deploy wrote it) reads it again and
retries, up to ${CONFLICT_ATTEMPTS} times, so remotes released in parallel all land.

Exit codes: 0 done, 1 refused or invalid, 2 conflict (still changing after every retry).`;

export type CliDeps = {
  fs: FsLike;
  hash: Hasher;
  /** An S3 client; bin/manifest.mjs builds one from the AWS SDK for an s3:// store. */
  s3?: S3Like;
  out: (line: string) => void;
  err: (line: string) => void;
  now?: () => Date;
  /** Waits between retries after a conflict; tests pass one that does not wait. */
  sleep?: (ms: number) => Promise<void>;
  random?: () => number;
};

/**
 * Runs a change, and runs it again (it reads remotes.json afresh each time) when another writer
 * changed the manifest between the read and the conditional write. The wait grows and is
 * jittered, so parallel deploys spread out instead of colliding again.
 */
async function retryingConflicts<T>(change: () => Promise<T>, deps: CliDeps): Promise<T> {
  const sleep = deps.sleep ?? ((ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms)));
  const random = deps.random ?? Math.random;
  for (let attempt = 1; ; attempt += 1) {
    try {
      return await change();
    } catch (err) {
      if (!(err instanceof ConflictError) || attempt >= CONFLICT_ATTEMPTS) throw err;
      const wait = Math.round(250 * attempt + random() * 750);
      deps.err(`remotes.json changed meanwhile; reading it again in ${wait} ms (try ${attempt + 1} of ${CONFLICT_ATTEMPTS}).`);
      await sleep(wait);
    }
  }
}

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

function parse(argv: string[]): { positional: string[]; store?: string; site?: string; first: boolean } {
  const positional: string[] = [];
  let first = false;
  let store: string | undefined;
  let site: string | undefined;
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i]!;
    if (arg === "--store") store = argv[++i];
    else if (arg.startsWith("--store=")) store = arg.slice("--store=".length);
    else if (arg === "--site") site = argv[++i];
    else if (arg.startsWith("--site=")) site = arg.slice("--site=".length);
    else if (arg === "--first") first = true;
    else positional.push(arg);
  }
  return { positional, store, site, first };
}

async function readDefinition(path: string, deps: CliDeps): Promise<RemoteDefinition> {
  let text: string;
  try {
    text = await deps.fs.readFile(path, "utf8");
  } catch {
    throw new ReleaseError(`Cannot read ${path}.`);
  }
  try {
    return JSON.parse(text) as RemoteDefinition;
  } catch {
    throw new ReleaseError(`${path} is not valid JSON.`);
  }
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
  const { positional, store: spec, site, first } = parse(argv);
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
      report(await retryingConflicts(() => setVersion(store, name, version, deps.now), deps), deps);
      return 0;
    }
    if (command === "add-remote" && name && version && extra.length === 0) {
      if (!site) {
        deps.err("add-remote needs --site <url>, the address the site is served from.");
        return 1;
      }
      const definition = await readDefinition(name, deps);
      report(await retryingConflicts(() => addRemote(store, definition, version, site, deps.now, { first }), deps), deps);
      return 0;
    }
    if (command === "rollback" && name && extra.length === 0) {
      report(await retryingConflicts(() => rollback(store, name, version, deps.now), deps), deps);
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
