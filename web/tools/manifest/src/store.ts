/**
 * Where releases live. Keys mirror the web bucket and CloudFront paths (plan, pipelines):
 * `remotes.json` is the manifest; `remotes/<name>/<version>/mf-manifest.json` marks that a
 * remote version's assets were uploaded.
 */
export const MANIFEST_KEY = "remotes.json";
export const HISTORY_KEY = "remotes-history.json";

export function assetKey(name: string, version: string): string {
  return `remotes/${name}/${version}/mf-manifest.json`;
}

export type StoredObject = { text: string; etag: string };

export type PutOptions = {
  /**
   * Conditional write. A string: write only if the object's current ETag equals it. `null`:
   * write only if the object does not exist. Omitted: write unconditionally.
   */
  ifMatch?: string | null;
  contentType?: string;
  cacheControl?: string;
};

/** The object store the tool works against: a local folder or an S3 bucket. */
export interface ObjectStore {
  /** Human-readable location, for messages. */
  readonly description: string;
  get(key: string): Promise<StoredObject | null>;
  /** Writes and returns the new ETag; throws ConflictError when the condition fails. */
  put(key: string, text: string, options?: PutOptions): Promise<string>;
  exists(key: string): Promise<boolean>;
}

/** The object changed (or appeared) between read and write: nothing was written. */
export class ConflictError extends Error {
  constructor(key: string) {
    super(`${key} changed since it was read; nothing was written. Run the command again.`);
    this.name = "ConflictError";
  }
}
