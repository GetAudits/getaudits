import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { render, screen, within } from "@testing-library/react";
import { axe } from "jest-axe";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { HostApp } from "../src/App";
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
    // 023: one audit strip, which the line under it puts in words, so it is hidden from readers.
    const strip = panel.querySelector(".ga-strip")!;
    const count = (kind: string) => (strip.querySelector(`.ga-strip__${kind}`)?.getAttribute("d")?.match(/M/g) ?? []).length;
    expect(strip.getAttribute("aria-hidden")).toBe("true");
    expect(within(panel).getByText("One audit, 44 questions. The tall marks are the three that failed.")).toBeTruthy();
    expect(count("p") + count("f") + count("n") + count("o")).toBe(44);
    expect(count("f")).toBe(3);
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
