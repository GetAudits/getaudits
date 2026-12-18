import { describe, expect, expectTypeOf, it, vi } from "vitest";
import { HOST_EVENTS, createEventBus, type HostEvents } from "../src";

describe("event bus", () => {
  it("delivers typed payloads and unsubscribes", () => {
    const bus = createEventBus();
    const handler = vi.fn();
    const off = bus.on("company-changed", (payload) => {
      expectTypeOf(payload).toEqualTypeOf<HostEvents["company-changed"]>();
      handler(payload.companyId);
    });
    bus.emit("company-changed", { companyId: "c".repeat(32) });
    expect(handler).toHaveBeenCalledWith("c".repeat(32));
    off();
    off();
    bus.emit("company-changed", { companyId: "d".repeat(32) });
    expect(handler).toHaveBeenCalledTimes(1);
    expect(bus.count("company-changed")).toBe(0);
  });

  it("keeps events apart", () => {
    const bus = createEventBus();
    const signedOut = vi.fn();
    bus.on("signed-out", signedOut);
    bus.emit("company-changed", { companyId: "a".repeat(32) });
    expect(signedOut).not.toHaveBeenCalled();
    bus.emit("signed-out", {});
    expect(signedOut).toHaveBeenCalledTimes(1);
  });

  it("a failing handler does not stop the others", () => {
    const onError = vi.fn();
    const bus = createEventBus(onError);
    const second = vi.fn();
    bus.on("signed-out", () => {
      throw new Error("remote bug");
    });
    bus.on("signed-out", second);
    bus.emit("signed-out", {});
    expect(second).toHaveBeenCalledTimes(1);
    expect(onError).toHaveBeenCalledWith(expect.any(Error), "signed-out");
  });

  it("a handler that unsubscribes during emit does not skip others", () => {
    const bus = createEventBus();
    const calls: string[] = [];
    const offA = bus.on("signed-out", () => {
      calls.push("a");
      offA();
    });
    bus.on("signed-out", () => calls.push("b"));
    bus.emit("signed-out", {});
    expect(calls).toEqual(["a", "b"]);
  });

  it("rejects unknown events and wrong payloads at compile time", () => {
    const bus = createEventBus();
    // @ts-expect-error unknown event name
    bus.on("company-deleted", () => {});
    // @ts-expect-error payload needs companyId
    bus.emit("company-changed", {});
    expect(HOST_EVENTS).toEqual(["company-changed", "signed-out"]);
  });
});
