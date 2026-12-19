import { act, renderHook } from "@testing-library/react";
import type { ApiClient } from "@getaudits/host-contract";
import { afterEach, describe, expect, it, vi } from "vitest";
import { HOST_ORIGIN, hostFetch } from "../src/api/client";
import { createClient } from "../src/api/generated/forms/client";
import { addPage } from "../src/builder/model";
import { AUTOSAVE_DELAY_MS, useDraft } from "../src/builder/useDraft";
import { checklist, fakeForms, hex } from "./fakeForms";

afterEach(() => vi.useRealTimers());

async function settle() {
  // Let pending promises (fetch, JSON parsing) run without moving the clock.
  for (let i = 0; i < 10; i += 1) await act(async () => vi.advanceTimersByTimeAsync(0));
}

describe("useDraft", () => {
  it("saves about two seconds after the last change, once for a burst of changes", async () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    expect(AUTOSAVE_DELAY_MS).toBe(2000);
    const forms = fakeForms([checklist(1)]);
    const client = createClient({ baseUrl: HOST_ORIGIN, fetch: hostFetch(forms.apiClient, "/api/forms/") });
    const { result, unmount } = renderHook(() => useDraft(client, hex(1)));
    await settle();
    expect(result.current.state.phase).toBe("ready");
    const saves = () => forms.calls.filter((c) => c.method === "PUT");

    act(() => result.current.edit(addPage));
    await act(async () => vi.advanceTimersByTimeAsync(1500));
    act(() => result.current.edit(addPage));
    await act(async () => vi.advanceTimersByTimeAsync(1900));
    expect(saves()).toHaveLength(0);
    expect(result.current.status).toBe("dirty");
    await act(async () => vi.advanceTimersByTimeAsync(200));
    await settle();
    expect(saves()).toHaveLength(1);
    expect((saves()[0]!.body.content as { pages: unknown[] }).pages).toHaveLength(3);
    expect(result.current.status).toBe("saved");

    // Leaving the builder saves at once.
    act(() => result.current.edit(addPage));
    unmount();
    await settle();
    expect(saves()).toHaveLength(2);
  });

  // Found by the end to end suite (003 T17): reloading after publish must not swap the builder for
  // a spinner, or the page loses its notes, focus and scroll position.
  it("keeps the loaded content on screen while it reloads, and ignores edits until it is back", async () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    const forms = fakeForms([checklist(1)]);
    let hold: (() => void) | null = null;
    // The second draft read (the reload) waits until the test lets it through.
    const slow: ApiClient = {
      async fetch(path, init = {}) {
        const method = (init.method ?? "GET").toUpperCase();
        if (method === "GET" && path.endsWith("/draft") && forms.calls.length > 0) {
          await new Promise<void>((resolve) => {
            hold = resolve;
          });
        }
        return forms.apiClient.fetch(path, init);
      },
    };
    const client = createClient({ baseUrl: HOST_ORIGIN, fetch: hostFetch(slow, "/api/forms/") });
    const { result } = renderHook(() => useDraft(client, hex(1)));
    await settle();
    expect(result.current.state.phase).toBe("ready");

    act(() => result.current.reload());
    await settle();
    expect(result.current.state.phase).toBe("ready");
    expect(result.current.refreshing).toBe(true);
    act(() => result.current.edit(addPage));
    expect(result.current.status).toBe("saved");

    act(() => hold?.());
    await settle();
    expect(result.current.refreshing).toBe(false);
    expect(result.current.state.phase).toBe("ready");
    expect(forms.calls.filter((c) => c.method === "PUT")).toHaveLength(0);
  });
});
