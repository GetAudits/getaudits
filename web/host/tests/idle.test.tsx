import { act, fireEvent, render, screen } from "@testing-library/react";
import { axe } from "jest-axe";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { HostApp } from "../src/App";
import { ACTIVITY_KEY, markActive } from "../src/session/activity";
import "../src/session/IdleGuard";
import "../src/shell/signIn";
import { makeAuth, makeFetch, makeLoader, makeMe } from "./fixtures";

// Signed out after the organisation's minutes without activity, with a warning a minute before.

const MINUTE = 60_000;
const governance = (sessionIdleMinutes?: number) => ({
  captureAtStart: "off" as const,
  captureAtCompletion: "off" as const,
  stampPhotos: false,
  galleryPhotoDetails: false,
  accuracyMeters: 100,
  dateFormat: "D MMM YYYY" as const,
  sessionIdleMinutes,
});

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  vi.useFakeTimers({ shouldAdvanceTime: true });
});
afterEach(() => vi.useRealTimers());

const pass = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));

async function open(minutes?: number) {
  const auth = makeAuth();
  const me = makeMe({ governance: governance(minutes) });
  const view = render(
    <MemoryRouter initialEntries={["/account"]}>
      <HostApp auth={auth} apiBase="" fetchImpl={makeFetch({ me }) as unknown as typeof fetch} loader={makeLoader()} />
    </MemoryRouter>,
  );
  await screen.findByRole("heading", { name: "My account", level: 1 });
  await pass(50);
  return { auth, ...view };
}

describe("idle sign-out", () => {
  it("warns after 14 minutes and signs out after 15, saying why", async () => {
    const { auth } = await open();
    await pass(13 * MINUTE);
    expect(screen.queryByRole("dialog")).toBeNull();
    await pass(MINUTE + 10_000);
    const dialog = screen.getByRole("dialog", { name: "Are you still there?" });
    vi.useRealTimers();
    expect(await axe(dialog)).toHaveNoViolations();
    vi.useFakeTimers({ shouldAdvanceTime: true, now: Date.now() + 15 * MINUTE });
    act(() => void window.dispatchEvent(new StorageEvent("storage", { key: ACTIVITY_KEY })));
    expect(await screen.findByText(/not used for a while/)).toBeTruthy();
    expect(auth.signOut).toHaveBeenCalled();
    expect(localStorage.getItem(ACTIVITY_KEY)).toBeNull();
  });

  it("Stay signed in starts the time again", async () => {
    const { auth } = await open();
    await pass(14 * MINUTE + 10_000);
    fireEvent.click(screen.getByRole("button", { name: "Stay signed in" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    await pass(13 * MINUTE);
    expect(auth.signOut).not.toHaveBeenCalled();
  });

  it("activity keeps the person signed in", async () => {
    const { auth } = await open();
    for (let i = 0; i < 4; i += 1) {
      await pass(10 * MINUTE);
      fireEvent.keyDown(document.body, { key: "a" });
    }
    expect(auth.signOut).not.toHaveBeenCalled();
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("uses the organisation's own limit", async () => {
    const { auth } = await open(5);
    await pass(5 * MINUTE + 10_000);
    expect(auth.signOut).toHaveBeenCalled();
  });

  it("follows a sign-out in another tab, without the idle message", async () => {
    const { auth } = await open();
    localStorage.removeItem(ACTIVITY_KEY);
    act(() => void window.dispatchEvent(new StorageEvent("storage", { key: ACTIVITY_KEY })));
    await screen.findByRole("heading", { name: "Sign in to GetAudits" });
    expect(auth.signOut).toHaveBeenCalled();
    expect(screen.queryByText(/not used for a while/)).toBeNull();
  });

  it("a page opened again after the limit starts signed out", async () => {
    markActive(15);
    vi.setSystemTime(Date.now() + 16 * MINUTE);
    const auth = makeAuth();
    render(
      <MemoryRouter initialEntries={["/account"]}>
        <HostApp auth={auth} apiBase="" fetchImpl={makeFetch() as unknown as typeof fetch} loader={makeLoader()} />
      </MemoryRouter>,
    );
    expect(await screen.findByText(/not used for a while/)).toBeTruthy();
    expect(auth.signOut).toHaveBeenCalled();
    expect(auth.restore).not.toHaveBeenCalled();
  });
});
