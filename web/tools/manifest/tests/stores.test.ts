import { describe, expect, it } from "vitest";
import { FsStore } from "../src/fsStore";
import { S3Store, type S3Like } from "../src/s3Store";
import { ConflictError } from "../src/store";
import { memoryFs, testHash } from "./memoryFs";

describe("FsStore conditional writes", () => {
  it("writes with a matching ETag and refuses a stale one", async () => {
    const fs = memoryFs({ "/root/remotes.json": "v1" });
    const store = new FsStore("/root", fs, testHash);
    const read = await store.get("remotes.json");
    expect(read).toEqual({ text: "v1", etag: testHash("v1") });
    const etag = await store.put("remotes.json", "v2", { ifMatch: read!.etag });
    expect(etag).toBe(testHash("v2"));
    await expect(store.put("remotes.json", "v3", { ifMatch: read!.etag })).rejects.toBeInstanceOf(ConflictError);
    expect(fs.files.get("/root/remotes.json")).toBe("v2");
  });

  it("ifMatch null writes only when the object does not exist", async () => {
    const fs = memoryFs({ "/root/a.json": "x" });
    const store = new FsStore("/root/", fs, testHash);
    await expect(store.put("a.json", "y", { ifMatch: null })).rejects.toBeInstanceOf(ConflictError);
    await store.put("b.json", "z", { ifMatch: null });
    expect(fs.files.get("/root/b.json")).toBe("z");
    expect([...fs.files.keys()].some((k) => k.includes(".tmp-"))).toBe(false);
  });

  it("returns null for a missing object and refuses keys that leave the root", async () => {
    const store = new FsStore("/root", memoryFs(), testHash);
    expect(await store.get("remotes.json")).toBeNull();
    expect(await store.exists("remotes.json")).toBe(false);
    await expect(store.get("../secrets")).rejects.toThrow(/Invalid store key/);
  });
});

function fakeS3(objects: Record<string, string>) {
  const calls: Parameters<S3Like["putObject"]>[0][] = [];
  const etags = new Map(Object.keys(objects).map((k) => [k, `"${testHash(objects[k]!)}"`]));
  const client: S3Like = {
    async getObject({ Key }) {
      return Key in objects ? { body: objects[Key]!, etag: etags.get(Key)! } : null;
    },
    async headObject({ Key }) {
      return Key in objects;
    },
    async putObject(input) {
      calls.push(input);
      const exists = input.Key in objects;
      if ((input.IfMatch && etags.get(input.Key) !== input.IfMatch) || (input.IfNoneMatch === "*" && exists)) {
        throw Object.assign(new Error("At least one of the pre-conditions you specified did not hold"), {
          name: "PreconditionFailed",
          $metadata: { httpStatusCode: 412 },
        });
      }
      objects[input.Key] = input.Body;
      etags.set(input.Key, `"${testHash(input.Body)}"`);
      return { etag: etags.get(input.Key)! };
    },
  };
  return { client, calls, objects };
}

describe("S3Store (fake client; untested against real S3)", () => {
  it("prefixes keys and sends If-Match with the ETag it read", async () => {
    const s3 = fakeS3({ "web/remotes.json": "v1" });
    const store = new S3Store(s3.client, "assets-bucket", "/web/");
    expect(store.description).toBe("s3://assets-bucket/web");
    const read = await store.get("remotes.json");
    await store.put("remotes.json", "v2", { ifMatch: read!.etag, cacheControl: "no-cache", contentType: "application/json" });
    expect(s3.calls[0]).toEqual({
      Bucket: "assets-bucket",
      Key: "web/remotes.json",
      Body: "v2",
      ContentType: "application/json",
      CacheControl: "no-cache",
      IfMatch: read!.etag,
      IfNoneMatch: undefined,
    });
    expect(await store.exists("remotes/configuration/1.0.0/mf-manifest.json")).toBe(false);
  });

  it("maps a failed precondition (412) to ConflictError", async () => {
    const s3 = fakeS3({ "remotes.json": "v1" });
    const store = new S3Store(s3.client, "b");
    await expect(store.put("remotes.json", "v2", { ifMatch: '"stale"' })).rejects.toBeInstanceOf(ConflictError);
    expect(s3.objects["remotes.json"]).toBe("v1");
  });

  it("ifMatch null sends If-None-Match: *", async () => {
    const s3 = fakeS3({ "remotes-history.json": "[]" });
    const store = new S3Store(s3.client, "b");
    await expect(store.put("remotes-history.json", "[1]", { ifMatch: null })).rejects.toBeInstanceOf(ConflictError);
    expect(s3.calls[0]!.IfNoneMatch).toBe("*");
  });

  it("passes other errors through", async () => {
    const client: S3Like = {
      getObject: async () => null,
      headObject: async () => false,
      putObject: async () => {
        throw Object.assign(new Error("Access Denied"), { name: "AccessDenied", $metadata: { httpStatusCode: 403 } });
      },
    };
    await expect(new S3Store(client, "b").put("k", "v")).rejects.toThrow("Access Denied");
  });
});
