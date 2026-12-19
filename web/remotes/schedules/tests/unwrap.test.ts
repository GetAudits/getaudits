import { describe, expect, it } from "vitest";
import { ApiFailure, isAbort, unwrap } from "../src/api/errors";

// The generated client catches a failed fetch and returns it as `{ error }` with no response,
// so a request cancelled by a newer one arrives as an error result, not as a thrown abort.
describe("unwrap", () => {
  it("passes a cancelled request on as an abort, not as a failure", async () => {
    const aborted = new DOMException("The operation was aborted.", "AbortError");
    const err = await unwrap(Promise.resolve({ error: aborted, response: undefined })).catch((e: unknown) => e);
    expect(isAbort(err)).toBe(true);
  });

  it("still turns an unreachable server into a failure", async () => {
    const err = await unwrap(Promise.resolve({ error: new TypeError("Failed to fetch"), response: undefined })).catch(
      (e: unknown) => e,
    );
    expect(err).toBeInstanceOf(ApiFailure);
  });

  it("returns the data of a good response", async () => {
    const response = new Response("{}", { status: 200 });
    await expect(unwrap(Promise.resolve({ data: { ok: 1 }, response }))).resolves.toEqual({ ok: 1 });
  });
});
