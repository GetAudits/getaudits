import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { HostApp } from "../src/App";
import { AUDITOR_WALKS, PARTS, swing, WELCOME_SCENE } from "../src/shell/sceneMotion";
import { json, makeAuth, makeFetch, makeLoader } from "./fixtures";

// 020 T1: every sign-in page has the brand panel beside the form card (FR-020-01 to 05).

function renderAt(path: string, kind: "cognito" | "fake" = "cognito") {
  const auth = kind === "cognito" ? { ...makeAuth(false), kind: "cognito" as const } : makeAuth(false);
  const base = makeFetch();
  const fetchImpl = vi.fn(async (url: string | URL | Request) =>
    String(url).includes("/api/platform/sign-in/") ? json({ passwordSignIn: true, mobileSignIn: false }) : base(url),
  );
  return render(
    <MemoryRouter initialEntries={[path]}>
      <HostApp auth={auth} apiBase="" fetchImpl={fetchImpl as unknown as typeof fetch} loader={makeLoader()} />
    </MemoryRouter>,
  );
}

describe("sign-in frame (020)", () => {
  it("shows the brand panel and the form card, with one level 1 heading (AC-020-01)", async () => {
    const { container } = renderAt("/login");
    const card = await screen.findByRole("region", { name: "Sign in to GetAudits" });
    expect(within(card).getByText("Welcome back. Use your work email.")).toBeTruthy();
    expect(within(card).getByLabelText(/^Email/)).toBeTruthy();
    const panel = screen.getByRole("complementary", { name: "About GetAudits" });
    expect(within(panel).getByText("Every answer, on the record.")).toBeTruthy();
    // The picture is a decoration: hidden from readers, with its story in the caption.
    expect(panel.querySelector(".ga-scene__art")!.getAttribute("aria-hidden")).toBe("true");
    expect(within(panel).getByText("Walk the site, check each thing, and see every problem through until it is fixed.")).toBeTruthy();
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.getByText(/All rights reserved/)).toBeTruthy();
    expect(await axe(container)).toHaveNoViolations();
  });

  it("frames the company sign-in address with its own lead line (AC-020-03)", async () => {
    renderAt("/login/acme");
    const card = await screen.findByRole("region", { name: "Sign in to GetAudits" });
    expect(within(card).getByText("Sign in with what your company offers.")).toBeTruthy();
    expect(screen.getByRole("complementary", { name: "About GetAudits" })).toBeTruthy();
  });

  it("frames the test sign-in of local builds too", async () => {
    renderAt("/login", "fake");
    const card = await screen.findByRole("region", { name: "Sign in to GetAudits" });
    expect(within(card).getByLabelText(/Test user subject/)).toBeTruthy();
  });

  it("stops its motion under reduced motion but keeps the busy spinner turning", () => {
    const css = readFileSync(resolve(process.cwd(), "src/shell/signIn.css"), "utf8");
    const reduced = css.slice(css.lastIndexOf("@media (prefers-reduced-motion: reduce)"));
    expect(reduced).toContain(".ga-signin *:not(.ga-button__spinner)");
    expect(reduced).toMatch(/animation:\s*none\s*!important/);
  });
});

describe("the moving picture (FR-020-07)", () => {
  const animated = Element.prototype as unknown as { animate?: unknown };
  afterEach(() => {
    delete animated.animate;
    vi.unstubAllGlobals();
  });
  const stub = () => {
    const made: { play: ReturnType<typeof vi.fn>; pause: ReturnType<typeof vi.fn>; cancel: ReturnType<typeof vi.fn> }[] = [];
    animated.animate = () => {
      const a = { play: vi.fn(), pause: vi.fn(), cancel: vi.fn() };
      made.push(a);
      return a;
    };
    return made;
  };

  it("moves every part, and can be paused and played", async () => {
    const made = stub();
    const { unmount } = renderAt("/login");
    await userEvent.click(await screen.findByRole("button", { name: "Pause animation" }));
    expect(made).toHaveLength(Object.keys(PARTS).length);
    expect(made.every((a) => a.pause.mock.calls.length === 1)).toBe(true);
    await userEvent.click(screen.getByRole("button", { name: "Play animation" }));
    expect(made.every((a) => a.play.mock.calls.length === 1)).toBe(true);
    unmount();
    expect(made.every((a) => a.cancel.mock.calls.length === 1)).toBe(true);
  });

  it("stands still for someone who asked for less motion, with nothing to pause", async () => {
    const made = stub();
    vi.stubGlobal("matchMedia", (query: string) => ({ matches: query.includes("reduce"), media: query, addEventListener: vi.fn(), removeEventListener: vi.fn() }));
    renderAt("/login");
    await screen.findByRole("region", { name: "Sign in to GetAudits" });
    expect(made).toHaveLength(0);
    expect(screen.queryByRole("button", { name: "Pause animation" })).toBeNull();
  });

  it("gives each part times that run from the start of the loop to its end, in order", () => {
    for (const [part, frames] of Object.entries({ ...PARTS, ...Object.fromEntries(Object.entries(WELCOME_SCENE.parts).map(([k, v]) => [`welcome ${k}`, v])), leg: swing(AUDITOR_WALKS, -20, 20) })) {
      const times = frames.map((f) => f.offset);
      expect([times[0], times.at(-1)], part).toEqual([0, 1]);
      expect([...times].sort((a, b) => a - b), part).toEqual(times);
    }
  });
});
