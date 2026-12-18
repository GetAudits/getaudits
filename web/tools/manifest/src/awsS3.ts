import type { S3Like } from "./s3Store";

/**
 * Adapts an AWS SDK v3 S3 client to the store's S3Like calls (plan A23, wired in T26).
 * The SDK is passed in, not imported, so this package's logic and tests do not load it;
 * bin/manifest.mjs loads `@aws-sdk/client-s3` only for an `s3://` store.
 */
type CommandClass = new (input: never) => unknown;

export type AwsSdk = {
  client: { send(command: never): Promise<unknown> };
  GetObjectCommand: CommandClass;
  PutObjectCommand: CommandClass;
  HeadObjectCommand: CommandClass;
};

type AwsError = { name?: string; $metadata?: { httpStatusCode?: number } };

/** A missing object. A missing bucket is a setup error and must not read as "no manifest yet". */
function isNotFound(err: unknown): boolean {
  const e = (err ?? {}) as AwsError;
  if (e.name === "NoSuchBucket") return false;
  return e.name === "NoSuchKey" || e.name === "NotFound" || e.$metadata?.httpStatusCode === 404;
}

/** Leaves out undefined fields, so the SDK sends no empty conditional headers. */
function defined<T extends Record<string, unknown>>(input: T): T {
  return Object.fromEntries(Object.entries(input).filter(([, v]) => v !== undefined)) as T;
}

export function fromAwsSdk(sdk: AwsSdk): S3Like {
  const send = (Command: CommandClass, input: Record<string, unknown>) =>
    sdk.client.send(new Command(defined(input) as never) as never) as Promise<Record<string, unknown>>;

  return {
    async getObject(input) {
      try {
        const out = await send(sdk.GetObjectCommand, input);
        const body = out.Body as { transformToString(): Promise<string> };
        return { body: await body.transformToString(), etag: String(out.ETag ?? "") };
      } catch (err) {
        if (isNotFound(err)) return null;
        throw err;
      }
    },
    async putObject(input) {
      const out = await send(sdk.PutObjectCommand, input);
      return { etag: String(out.ETag ?? "") };
    },
    async headObject(input) {
      try {
        await send(sdk.HeadObjectCommand, input);
        return true;
      } catch (err) {
        if (isNotFound(err)) return false;
        throw err;
      }
    },
  };
}
