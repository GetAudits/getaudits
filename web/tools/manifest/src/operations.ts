import { validateRemotesManifest, type RemoteEntry, type RemotesManifest } from "@getaudits/host-contract/manifest";
import { assetKey, ConflictError, HISTORY_KEY, MANIFEST_KEY, type ObjectStore } from "./store";

/** A refusal the user can act on (bad input, missing version, invalid manifest). */
export class ReleaseError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "ReleaseError";
  }
}

const SEMVER = /^\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?$/;

/** Served with `no-cache` so a release or rollback reaches users on their next load (research Q7). */
const MANIFEST_PUT = { contentType: "application/json", cacheControl: "no-cache" } as const;

export type HistoryEntry = { name: string; from: string; to: string; at: string };

export type Change = {
  name: string;
  from: string;
  to: string;
  entry: string;
  /** False when the remote already ran this version, so nothing was written. */
  written: boolean;
  /** Set when the manifest was written but the history file was not. */
  historyWarning?: string;
};

export type VerifyResult = { ok: boolean; problems: string[] };

function serialise(manifest: RemotesManifest): string {
  return `${JSON.stringify(manifest, null, 2)}\n`;
}

async function readManifest(store: ObjectStore): Promise<{ manifest: RemotesManifest; etag: string }> {
  const stored = await store.get(MANIFEST_KEY);
  if (!stored) throw new ReleaseError(`No ${MANIFEST_KEY} in ${store.description}.`);
  let data: unknown;
  try {
    data = JSON.parse(stored.text);
  } catch {
    throw new ReleaseError(`${MANIFEST_KEY} is not valid JSON; fix it before releasing.`);
  }
  const result = validateRemotesManifest(data);
  if (!result.ok) {
    throw new ReleaseError(`${MANIFEST_KEY} is invalid; fix it before releasing:\n- ${result.errors.join("\n- ")}`);
  }
  return { manifest: result.manifest, etag: stored.etag };
}

/** The entry URL with its version folder swapped; refuses URLs not laid out as versioned paths. */
function entryFor(remote: RemoteEntry, version: string): string {
  const from = `/remotes/${remote.name}/${remote.version}/mf-manifest.json`;
  const url = new URL(remote.entry);
  if (!url.pathname.endsWith(from)) {
    throw new ReleaseError(
      `${remote.name}: entry ${remote.entry} does not end with ${from}, so the tool cannot change its version safely.`,
    );
  }
  url.pathname = `${url.pathname.slice(0, -from.length)}/remotes/${remote.name}/${version}/mf-manifest.json`;
  return url.toString();
}

/**
 * Checks the manifest: valid against the schema, every entry URL a versioned path that matches
 * its version, and every version's assets present in the store.
 */
export async function verify(store: ObjectStore): Promise<VerifyResult> {
  let manifest: RemotesManifest;
  try {
    ({ manifest } = await readManifest(store));
  } catch (err) {
    if (err instanceof ReleaseError) return { ok: false, problems: [err.message] };
    throw err;
  }
  const problems: string[] = [];
  for (const remote of manifest.remotes) {
    const expected = `/remotes/${remote.name}/${remote.version}/mf-manifest.json`;
    if (!new URL(remote.entry).pathname.endsWith(expected)) {
      problems.push(`${remote.name}: entry ${remote.entry} does not end with ${expected}.`);
    }
    if (!(await store.exists(assetKey(remote.name, remote.version)))) {
      problems.push(`${remote.name} ${remote.version}: assets not found at ${assetKey(remote.name, remote.version)}.`);
    }
  }
  return { ok: problems.length === 0, problems };
}

/** How often a history append re-reads and tries again after another writer changed the file. */
export const HISTORY_ATTEMPTS = 8;

async function appendHistory(store: ObjectStore, entry: HistoryEntry): Promise<string | undefined> {
  let reason = "";
  for (let attempt = 1; attempt <= HISTORY_ATTEMPTS; attempt += 1) {
    try {
      const stored = await store.get(HISTORY_KEY);
      const list = stored ? (JSON.parse(stored.text) as HistoryEntry[]) : [];
      if (!Array.isArray(list)) throw new Error(`${HISTORY_KEY} is not a list`);
      list.push(entry);
      await store.put(HISTORY_KEY, `${JSON.stringify(list, null, 2)}\n`, {
        ifMatch: stored ? stored.etag : null,
        contentType: "application/json",
      });
      return undefined;
    } catch (err) {
      reason = err instanceof Error ? err.message : String(err);
      // Parallel deploys append at the same moment: re-read and append to the newer list.
      if (!(err instanceof ConflictError)) break;
    }
  }
  return `The manifest was updated, but ${HISTORY_KEY} was not (${reason}). "rollback" without a version will not know this change.`;
}

/**
 * Points one remote's manifest entry at `version` (FR-001-17, FR-001-18). Only that entry's
 * `version` and `entry` change; the write is conditional on the manifest's ETag.
 */
export async function setVersion(
  store: ObjectStore,
  name: string,
  version: string,
  now: () => Date = () => new Date(),
): Promise<Change> {
  if (!SEMVER.test(version)) throw new ReleaseError(`"${version}" is not a version like 1.2.0.`);
  const { manifest, etag } = await readManifest(store);
  const remote = manifest.remotes.find((r) => r.name === name);
  if (!remote) {
    const known = manifest.remotes.map((r) => r.name).join(", ") || "none";
    throw new ReleaseError(`No remote named "${name}" in ${MANIFEST_KEY} (remotes: ${known}).`);
  }
  if (remote.version === version) {
    return { name, from: version, to: version, entry: remote.entry, written: false };
  }
  if (!(await store.exists(assetKey(name, version)))) {
    throw new ReleaseError(
      `${name} ${version} has no assets at ${assetKey(name, version)} in ${store.description}; upload it first. Nothing was changed.`,
    );
  }
  const entry = entryFor(remote, version);
  const from = remote.version;
  const updated: RemotesManifest = {
    ...manifest,
    remotes: manifest.remotes.map((r) => (r.name === name ? { ...r, version, entry } : r)),
  };
  const check = validateRemotesManifest(updated);
  if (!check.ok) throw new ReleaseError(`The change would make ${MANIFEST_KEY} invalid: ${check.errors.join("; ")}`);
  await store.put(MANIFEST_KEY, serialise(updated), { ...MANIFEST_PUT, ifMatch: etag });
  const historyWarning = await appendHistory(store, { name, from, to: version, at: now().toISOString() });
  return { name, from, to: version, entry, written: true, ...(historyWarning ? { historyWarning } : {}) };
}

/** A copy with object keys in order, so two entries compare by content. */
function sorted(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(sorted);
  if (value && typeof value === "object") {
    return Object.fromEntries(
      Object.keys(value as Record<string, unknown>)
        .sort()
        .map((k) => [k, sorted((value as Record<string, unknown>)[k])]),
    );
  }
  return value;
}

/** What a remote's own `remote.json` holds: its entry without the version fields. */
export type RemoteDefinition = Omit<RemoteEntry, "version" | "entry">;

/**
 * Adds a remote that is not yet in the manifest (its first release), pointing at an uploaded
 * version under `siteUrl`. Creates the manifest when there is none. A remote already listed keeps
 * its version and entry, so a pipeline can run this on every deploy and then `setVersion`; its
 * other fields are refreshed from `remote.json` when they differ (#536). The write is
 * conditional, like every other change.
 */
export async function addRemote(
  store: ObjectStore,
  remote: RemoteDefinition,
  version: string,
  siteUrl: string,
  now: () => Date = () => new Date(),
  options: { first?: boolean } = {},
): Promise<Change> {
  if (!SEMVER.test(version)) throw new ReleaseError(`"${version}" is not a version like 1.2.0.`);
  let site: URL;
  try {
    site = new URL(siteUrl);
  } catch {
    throw new ReleaseError(`"${siteUrl}" is not a site address like https://example.com.`);
  }
  const existing = await store.get(MANIFEST_KEY);
  const { manifest, etag } = existing
    ? await readManifest(store)
    : { manifest: { schema: 1, remotes: [] } as RemotesManifest, etag: null };
  const current = manifest.remotes.find((r) => r.name === remote.name);
  if (current) {
    // Already listed: pipelines run add-remote on every deploy, then set-version. Its details
    // (label, path, requires, menu group and icon) follow remote.json, so a field added after the
    // first deploy reaches the live menu (#536); version and entry stay set-version's job.
    const refreshed: RemoteEntry = { ...remote, version: current.version, entry: current.entry };
    const unchanged = { name: remote.name, from: current.version, to: current.version, entry: current.entry };
    if (JSON.stringify(sorted(refreshed)) === JSON.stringify(sorted(current))) return { ...unchanged, written: false };
    const updated: RemotesManifest = {
      ...manifest,
      remotes: manifest.remotes.map((r) => (r.name === remote.name ? refreshed : r)),
    };
    const check = validateRemotesManifest(updated);
    if (!check.ok) throw new ReleaseError(`The change would make ${MANIFEST_KEY} invalid: ${check.errors.join("; ")}`);
    await store.put(MANIFEST_KEY, serialise(updated), { ...MANIFEST_PUT, ifMatch: etag });
    return { ...unchanged, written: true };
  }
  if (!(await store.exists(assetKey(remote.name, version)))) {
    throw new ReleaseError(
      `${remote.name} ${version} has no assets at ${assetKey(remote.name, version)} in ${store.description}; upload it first. Nothing was changed.`,
    );
  }
  const base = site.toString().replace(/\/+$/, "");
  const entry = `${base}/${assetKey(remote.name, version)}`;
  const updated: RemotesManifest = {
    ...manifest,
    // `first` lists it before the others: the host's home opens the first remote a user may use.
    remotes: options.first
      ? [{ ...remote, version, entry }, ...manifest.remotes]
      : [...manifest.remotes, { ...remote, version, entry }],
  };
  const check = validateRemotesManifest(updated);
  if (!check.ok) throw new ReleaseError(`The change would make ${MANIFEST_KEY} invalid: ${check.errors.join("; ")}`);
  await store.put(MANIFEST_KEY, serialise(updated), { ...MANIFEST_PUT, ifMatch: etag });
  const historyWarning = await appendHistory(store, { name: remote.name, from: "none", to: version, at: now().toISOString() });
  return { name: remote.name, from: "none", to: version, entry, written: true, ...(historyWarning ? { historyWarning } : {}) };
}

/**
 * Rolls a remote back. With a version this is `setVersion`; without one it goes back to the
 * version the history file records before the current one.
 */
export async function rollback(
  store: ObjectStore,
  name: string,
  version?: string,
  now: () => Date = () => new Date(),
): Promise<Change> {
  if (version) return setVersion(store, name, version, now);
  const { manifest } = await readManifest(store);
  const current = manifest.remotes.find((r) => r.name === name)?.version;
  if (!current) throw new ReleaseError(`No remote named "${name}" in ${MANIFEST_KEY}.`);
  const stored = await store.get(HISTORY_KEY);
  const history = stored ? (JSON.parse(stored.text) as HistoryEntry[]) : [];
  const last = [...history].reverse().find((h) => h.name === name && h.to === current);
  if (!last) {
    throw new ReleaseError(`No earlier version of ${name} is recorded before ${current}; name the version to roll back to.`);
  }
  return setVersion(store, name, last.from, now);
}
