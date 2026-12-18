import { ConflictError, type ObjectStore, type PutOptions, type StoredObject } from "./store";

/**
 * The S3 calls the store needs, shaped after GetObject, PutObject and HeadObject. A real client
 * is wired in by the deploy pipeline (T26); this package does not depend on the AWS SDK.
 * PutObject supports `If-Match` and `If-None-Match: *` and answers 412 when they fail.
 */
export interface S3Like {
  getObject(input: { Bucket: string; Key: string }): Promise<{ body: string; etag: string } | null>;
  putObject(input: {
    Bucket: string;
    Key: string;
    Body: string;
    ContentType?: string;
    CacheControl?: string;
    IfMatch?: string;
    IfNoneMatch?: string;
  }): Promise<{ etag: string }>;
  headObject(input: { Bucket: string; Key: string }): Promise<boolean>;
}

function isPreconditionFailed(err: unknown): boolean {
  if (typeof err !== "object" || err === null) return false;
  const e = err as { name?: unknown; $metadata?: { httpStatusCode?: unknown }; statusCode?: unknown };
  return (
    e.name === "PreconditionFailed" ||
    e.$metadata?.httpStatusCode === 412 ||
    e.statusCode === 412 ||
    // 409 ConditionalRequestConflict for two conditional writes racing on one key: from memory
    // of the S3 docs, not verified here. Treating it as a conflict is the safe reading either way.
    e.name === "ConditionalRequestConflict" ||
    e.$metadata?.httpStatusCode === 409
  );
}

/** S3 store. Untested against real S3 locally (no cloud access in development). */
export class S3Store implements ObjectStore {
  readonly description: string;
  private readonly prefix: string;

  constructor(
    private readonly client: S3Like,
    private readonly bucket: string,
    prefix = "",
  ) {
    this.prefix = prefix.replace(/^\/+|\/+$/g, "");
    this.description = `s3://${bucket}/${this.prefix}`;
  }

  private key(key: string): string {
    return this.prefix ? `${this.prefix}/${key}` : key;
  }

  async get(key: string): Promise<StoredObject | null> {
    const found = await this.client.getObject({ Bucket: this.bucket, Key: this.key(key) });
    return found ? { text: found.body, etag: found.etag } : null;
  }

  async put(key: string, text: string, options: PutOptions = {}): Promise<string> {
    try {
      const { etag } = await this.client.putObject({
        Bucket: this.bucket,
        Key: this.key(key),
        Body: text,
        ContentType: options.contentType,
        CacheControl: options.cacheControl,
        IfMatch: typeof options.ifMatch === "string" ? options.ifMatch : undefined,
        IfNoneMatch: options.ifMatch === null ? "*" : undefined,
      });
      return etag;
    } catch (err) {
      if (isPreconditionFailed(err)) throw new ConflictError(key);
      throw err;
    }
  }

  exists(key: string): Promise<boolean> {
    return this.client.headObject({ Bucket: this.bucket, Key: this.key(key) });
  }
}
