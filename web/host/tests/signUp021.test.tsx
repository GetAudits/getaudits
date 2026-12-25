import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { HostApp } from "../src/App";
import { json, makeAuth, makeFetch, makeLoader } from "./fixtures";

// 021 T2: sign up for a 14-day free trial (FR-021-01, 04, 08; AC-021-05). Made-up values only.

const SIGN_UP = "/api/platform/sign-up";

function cognitoAuth() {
  return { ...makeAuth(false), kind: "cognito" as const };
}

function signUpFetch(answer: () => Response) {
  const base = makeFetch();
  return vi.fn(async (url: string | URL | Request) => {
    if (String(url).endsWith(SIGN_UP)) return answer();
    return base(url);
  });
}

function renderAt(fetchImpl: ReturnType<typeof vi.fn>, path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <HostApp
        auth={cognitoAuth()}
        apiBase=""
        fetchImpl={fetchImpl as unknown as typeof fetch}
        loader={makeLoader()}
      />
    </MemoryRouter>,
  );
}

async function fillIn(user: ReturnType<typeof userEvent.setup>) {
  await user.type(await screen.findByLabelText(/^Company name/), "Kitchen Co");
  await user.type(screen.getByLabelText(/^First name/), "Asha");
  await user.type(screen.getByLabelText(/^Last name/), "Rao");
  await user.type(screen.getByLabelText(/^Work email/), "asha@example.test");
  await user.click(screen.getByRole("button", { name: "Start free trial" }));
}

function problem(status: number, code: string, message: string) {
  return new Response(JSON.stringify({ error: { code, message } }), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("sign-up page", () => {
  it("starts a trial and says where to sign in", async () => {
    const user = userEvent.setup();
    const fetchImpl = signUpFetch(() =>
      json({ companyCode: "KITCHENCO", signInPath: "/login/KITCHENCO", trialDays: 14 }, 201),
    );
    const { container } = renderAt(fetchImpl, "/sign-up");
    expect(
      await screen.findByRole("heading", { level: 1, name: "Start your free trial" }),
    ).toBeTruthy();
    // The page says what the trial gives and what follows it (FR-021-03, 06).
    const how = screen.getByRole("complementary", { name: "How the trial works" });
    expect(within(how).getAllByRole("listitem")).toHaveLength(3);
    expect(within(how).getByText(/5 Full, 5 Lite and 5 Guest licences/)).toBeTruthy();
    expect(within(how).getByText(/read only, and nothing is deleted/)).toBeTruthy();
    expect(await axe(container)).toHaveNoViolations();
    await fillIn(user);
    expect(await screen.findByRole("heading", { level: 1, name: "Check your email" })).toBeTruthy();
    expect(screen.getByText(/14-day free trial has started/)).toBeTruthy();
    expect(screen.getByText(/\/login\/KITCHENCO$/)).toBeTruthy();
    expect(screen.getByRole("link", { name: "Go to sign in" }).getAttribute("href")).toBe(
      "/login/KITCHENCO",
    );
    const calls = fetchImpl.mock.calls as unknown as [string, RequestInit][];
    const call = calls.find(([url]) => String(url).endsWith(SIGN_UP));
    expect(JSON.parse(String(call?.[1].body))).toEqual({
      companyName: "Kitchen Co",
      firstName: "Asha",
      lastName: "Rao",
      email: "asha@example.test",
      website: "",
    });
    expect(await axe(container)).toHaveNoViolations();
  });

  it("says to sign in when the email already has an account", async () => {
    const user = userEvent.setup();
    const fetchImpl = signUpFetch(() =>
      problem(409, "email_in_use", "This email already has an account. Sign in instead."),
    );
    renderAt(fetchImpl, "/sign-up");
    await fillIn(user);
    expect(
      await screen.findByText("This email already has an account. Sign in instead."),
    ).toBeTruthy();
    expect(screen.getByRole("link", { name: "Sign in" }).getAttribute("href")).toBe("/login");
  });

  it("says sign-up is busy past the limits", async () => {
    const user = userEvent.setup();
    renderAt(
      signUpFetch(() => problem(429, "sign_up_busy", "Sign-up is busy. Try again later.")),
      "/sign-up",
    );
    await fillIn(user);
    expect(await screen.findByText("Sign-up is busy. Try again later.")).toBeTruthy();
  });

  it("keeps the hidden field away from people", async () => {
    renderAt(
      signUpFetch(() => json({})),
      "/sign-up",
    );
    await screen.findByLabelText(/^Company name/);
    expect(screen.queryByRole("textbox", { name: "Website" })).toBeNull();
  });

  it("links from sign-in to the free trial", async () => {
    renderAt(
      signUpFetch(() => json({})),
      "/login",
    );
    const link = await screen.findByRole("link", { name: "Start a 14-day free trial" });
    expect(link.getAttribute("href")).toBe("/sign-up");
    await waitFor(() => expect(screen.getByText(/New to GetAudits\?/)).toBeTruthy());
  });
});
