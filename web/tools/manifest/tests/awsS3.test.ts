import { describe, expect, it } from "vitest";
import { fromAwsSdk } from "../src/awsS3";

// A stand-in for the AWS SDK v3 client: commands are plain classes holding their input, and
// `send` answers from a script. The real SDK is loaded only by bin/manifest.mjs.
class Command {
  constructor(readonly input: Record<string, unknown>) {}
}
class GetObjectCommand extends Command {}
class PutObjectCommand extends Command {}
class HeadObjectCommand extends Command {}

function sdk(answer: (command: Command) => unknown) {
  const sent: Command[] = [];
  const client = {
    send: async (command: Command) => {
      sent.push(command);
      const result = answer(command);
      if (result instanceof Error) throw result;
      return result;
    },
  };
  return { sent, s3: fromAwsSdk({ client, GetObjectCommand, PutObjectCommand, HeadObjectCommand }) };
}

function awsError(name: string, status: number): Error {
  return Object.assign(new Error(name), { name, $metadata: { httpStatusCode: status } });
}

describe("fromAwsSdk", () => {
  it("reads an object's text and ETag", async () => {
    const { s3, sent } = sdk(() => ({ Body: { transformToString: async () => "{}" }, ETag: '"e1"' }));
    await expect(s3.getObject({ Bucket: "b", Key: "remotes.json" })).resolves.toEqual({ body: "{}", etag: '"e1"' });
    expect(sent[0]).toBeInstanceOf(GetObjectCommand);
    expect(sent[0]!.input).toEqual({ Bucket: "b", Key: "remotes.json" });
  });

  it("answers null for a missing object", async () => {
    const { s3 } = sdk(() => awsError("NoSuchKey", 404));
    await expect(s3.getObject({ Bucket: "b", Key: "x" })).resolves.toBeNull();
  });

  it("passes conditional write headers through and returns the new ETag", async () => {
    const { s3, sent } = sdk(() => ({ ETag: '"e2"' }));
    const input = { Bucket: "b", Key: "remotes.json", Body: "{}", IfMatch: '"e1"', CacheControl: "no-cache" };
    await expect(s3.putObject(input)).resolves.toEqual({ etag: '"e2"' });
    expect(sent[0]).toBeInstanceOf(PutObjectCommand);
    expect(sent[0]!.input).toEqual(input);
  });

  it("drops undefined fields so the SDK sends no empty headers", async () => {
    const { s3, sent } = sdk(() => ({ ETag: '"e2"' }));
    await s3.putObject({ Bucket: "b", Key: "k", Body: "x", IfMatch: undefined, IfNoneMatch: "*" });
    expect(sent[0]!.input).toEqual({ Bucket: "b", Key: "k", Body: "x", IfNoneMatch: "*" });
  });

  it("lets a failed precondition reach the store as an error", async () => {
    const { s3 } = sdk(() => awsError("PreconditionFailed", 412));
    await expect(s3.putObject({ Bucket: "b", Key: "k", Body: "x", IfMatch: '"old"' })).rejects.toMatchObject({
      name: "PreconditionFailed",
    });
  });

  it("checks existence with HeadObject", async () => {
    const found = sdk(() => ({}));
    await expect(found.s3.headObject({ Bucket: "b", Key: "k" })).resolves.toBe(true);
    expect(found.sent[0]).toBeInstanceOf(HeadObjectCommand);
    const missing = sdk(() => awsError("NotFound", 404));
    await expect(missing.s3.headObject({ Bucket: "b", Key: "k" })).resolves.toBe(false);
  });

  it("reports a missing bucket as an error, not as a missing object", async () => {
    const { s3 } = sdk(() => awsError("NoSuchBucket", 404));
    await expect(s3.getObject({ Bucket: "b", Key: "k" })).rejects.toMatchObject({ name: "NoSuchBucket" });
  });

  it("does not hide other errors", async () => {
    const { s3 } = sdk(() => awsError("AccessDenied", 403));
    await expect(s3.headObject({ Bucket: "b", Key: "k" })).rejects.toMatchObject({ name: "AccessDenied" });
    await expect(s3.getObject({ Bucket: "b", Key: "k" })).rejects.toMatchObject({ name: "AccessDenied" });
  });
});
