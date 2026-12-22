// Parallel deploys: each remote's job changes remotes.json at the same time, so a conditional
// write can lose the race. The CLI reads the manifest again and retries instead of failing.
import { describe, expect, it } from "vitest";
import { CONFLICT_ATTEMPTS, run } from "../src/cli";
import type { S3Like } from "../src/s3Store";
import { manifestText } from "./memoryFs";

/** An S3 bucket whose first `racing` writes to remotes.json lose to another writer. */
function racingS3(racing: number) {
  const objects: Record<string, string> = {
    "remotes.json": manifestText({ forms: "1.0.0" }),
    "remotes/forms/1.1.0/mf-manifest.json": "{}",
  };
  let version = 0;
  let lost = 0;
  const client: S3Like = {
    async getObject({ Key }) {
      return Key in objects ? { body: objects[Key]!, etag: `"${Key}-${version}"` } : null;
    },
    async headObject({ Key }) {
      return Key in objects;
    },
    async putObject(input) {
      if (input.Key === "remotes.json" && lost < racing) {
        lost += 1;
        version += 1; // another deploy wrote it between our read and our write
        throw Object.assign(new Error("precondition"), { name: "PreconditionFailed" });
      }
      objects[input.Key] = input.Body;
      version += 1;
      return { etag: `"${input.Key}-${version}"` };
    },
  };
  return { client, objects };
}

function deps(s3: S3Like, waits: number[], err: string[]) {
  return {
    fs: {} as never,
    hash: (text: string) => text,
    s3,
    out: () => undefined,
    err: (line: string) => err.push(line),
    now: () => new Date("2026-12-22T10:00:00Z"),
    sleep: async (ms: number) => {
      waits.push(ms);
    },
    random: () => 0.5,
  };
}

describe("conflicts with a parallel deploy", () => {
  it("reads remotes.json again and lands the change", async () => {
    const s3 = racingS3(3);
    const waits: number[] = [];
    const err: string[] = [];
    const code = await run(["set-version", "forms", "1.1.0", "--store", "s3://bucket"], deps(s3.client, waits, err));
    expect(code).toBe(0);
    expect(JSON.parse(s3.objects["remotes.json"]!).remotes[0].version).toBe("1.1.0");
    expect(waits).toEqual([625, 875, 1125]);
    expect(err[0]).toMatch(/changed meanwhile; reading it again/);
  });

  it("gives up with exit code 2 when it keeps losing", async () => {
    const s3 = racingS3(CONFLICT_ATTEMPTS);
    const waits: number[] = [];
    const code = await run(["set-version", "forms", "1.1.0", "--store", "s3://bucket"], deps(s3.client, waits, []));
    expect(code).toBe(2);
    expect(waits).toHaveLength(CONFLICT_ATTEMPTS - 1);
    expect(JSON.parse(s3.objects["remotes.json"]!).remotes[0].version).toBe("1.0.0");
  });
});
