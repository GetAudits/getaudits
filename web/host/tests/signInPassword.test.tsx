import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { HostApp } from "../src/App";
import { json, makeAuth, makeFetch, makeLoader } from "./fixtures";

// 013 T9: GetAudits' own email and password sign-in page (FR-013-06, 07; AC-013-05, 06).
// Made-up values only.

const TOKENS = { idToken: "id", accessToken: "access", expiresIn: 3600 };
const PASSWORD = "/api/platform/sign-in/password";

function cognitoAuth() {
  return { ...makeAuth(false), kind: "cognito" as const };
}

function signInFetch(answers: Record<string, Response | (() => Response)>, methods?: unknown) {
  const base = makeFetch();
  return vi.fn(async (url: string | URL | Request) => {
    const path = String(url);
    for (const [suffix, answer] of Object.entries(answers)) {
      if (path.endsWith(suffix)) return typeof answer === "function" ? answer() : answer.clone();
    }
    if (methods && path.includes("/api/platform/sign-in/")) return json(methods);
    return base(url);
  });
}

function bodyOf(fetchImpl: ReturnType<typeof vi.fn>, suffix: string): unknown {
  const call = fetchImpl.mock.calls.find(([url]) => String(url).endsWith(suffix));
  return call ? JSON.parse(String((call[1] as RequestInit).body)) : undefined;
}

function renderAt(
  auth: ReturnType<typeof cognitoAuth>,
  fetchImpl: ReturnType<typeof vi.fn>,
  path: string,
) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <HostApp
        auth={auth}
        apiBase=""
        fetchImpl={fetchImpl as unknown as typeof fetch}
        loader={makeLoader()}
      />
    </MemoryRouter>,
  );
}

async function fillIn(user: ReturnType<typeof userEvent.setup>, password = "Right-password-1") {
  await user.type(await screen.findByLabelText(/^Email/), "owner@example.test");
  await user.type(screen.getByLabelText(/^Password/), password);
  await user.click(screen.getByRole("button", { name: "Sign in" }));
}

describe("own sign-in page", () => {
  it("signs in with email and password and keeps the tokens", async () => {
    const user = userEvent.setup();
    const auth = cognitoAuth();
    const fetchImpl = signInFetch({ [PASSWORD]: json({ tokens: TOKENS }) });
    const { container } = renderAt(auth, fetchImpl, "/login");
    expect(await screen.findByLabelText(/^Email/)).toBeTruthy();
    expect(await axe(container)).toHaveNoViolations();
    await fillIn(user);
    await waitFor(() => expect(auth.useTokens).toHaveBeenCalledWith(TOKENS));
    expect(bodyOf(fetchImpl, PASSWORD)).toEqual({
      email: "owner@example.test",
      password: "Right-password-1",
    });
    expect(auth.signIn).not.toHaveBeenCalled();
    expect(await screen.findByRole("button", { name: /^Account, / })).toBeTruthy();
  });

  it("shows a wrong password and stays signed out", async () => {
    const user = userEvent.setup();
    const auth = cognitoAuth();
    const wrong = () =>
      json({ error: { code: "sign_in_wrong", message: "The email or password is wrong" } }, 401);
    renderAt(auth, signInFetch({ [PASSWORD]: wrong }), "/login");
    await fillIn(user, "nope");
    expect(await screen.findByText("The email or password is wrong")).toBeTruthy();
    expect(auth.useTokens).not.toHaveBeenCalled();
  });

  it("asks an invited person for their own password, then signs in", async () => {
    const user = userEvent.setup();
    const auth = cognitoAuth();
    const fetchImpl = signInFetch({
      [PASSWORD]: json({ newPasswordSession: "s1" }),
      [`${PASSWORD}/new`]: json(TOKENS),
    });
    renderAt(auth, fetchImpl, "/login");
    await fillIn(user, "Temporary-1");
    const proposed = await screen.findByLabelText(/^New password/);
    await user.type(proposed, "A-new-password-2");
    await user.type(screen.getByLabelText(/^Repeat the new password/), "Different-3");
    await user.click(screen.getByRole("button", { name: "Set password and sign in" }));
    expect(await screen.findByText("The two passwords are not the same")).toBeTruthy();
    expect(bodyOf(fetchImpl, `${PASSWORD}/new`)).toBeUndefined();

    await user.clear(screen.getByLabelText(/^Repeat the new password/));
    await user.type(screen.getByLabelText(/^Repeat the new password/), "A-new-password-2");
    await user.click(screen.getByRole("button", { name: "Set password and sign in" }));
    await waitFor(() => expect(auth.useTokens).toHaveBeenCalledWith(TOKENS));
    expect(bodyOf(fetchImpl, `${PASSWORD}/new`)).toEqual({
      email: "owner@example.test",
      session: "s1",
      newPassword: "A-new-password-2",
    });
  });

  it("shows the form on the tenant's address where password sign-in is on", async () => {
    const user = userEvent.setup();
    const auth = cognitoAuth();
    const fetchImpl = signInFetch(
      { [PASSWORD]: json({ tokens: TOKENS }) },
      { passwordSignIn: true, mobileSignIn: false },
    );
    renderAt(auth, fetchImpl, "/login/acme");
    await fillIn(user);
    await waitFor(() => expect(auth.useTokens).toHaveBeenCalledWith(TOKENS));
    expect(screen.queryByRole("button", { name: "Sign in with email and password" })).toBeNull();
  });
});

describe("staff sign-in (033; FR-033-12, 13)", () => {
  it("says it is for staff, asks the server to check that, and opens the staff pages", async () => {
    const user = userEvent.setup();
    const auth = cognitoAuth();
    const wrong = { error: { code: "sign_in_wrong", message: "The email or password is wrong" } };
    let tries = 0;
    const fetchImpl = signInFetch({
      [PASSWORD]: () => (tries++ ? json({ secondStepSession: "held" }) : json(wrong, 401)),
      [`${PASSWORD}/code`]: json(TOKENS),
    });
    const { container } = renderAt(auth, fetchImpl, "/staff/sign-in");
    expect(await screen.findByRole("heading", { level: 1, name: "Staff sign-in" })).toBeTruthy();
    expect(screen.queryByRole("link", { name: /free trial/ })).toBeNull();
    expect(screen.getByRole("link", { name: "Sign in to your organisation" }).getAttribute("href")).toBe("/login");
    await fillIn(user);
    expect(await screen.findByText("The email or password is wrong")).toBeTruthy();
    expect(bodyOf(fetchImpl, PASSWORD)).toMatchObject({ staff: true });
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    await user.type(await screen.findByLabelText(/^Code from your app/), "123456");
    expect(await axe(container)).toHaveNoViolations();
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() => expect(auth.useTokens).toHaveBeenCalledWith(TOKENS));
  });
});
