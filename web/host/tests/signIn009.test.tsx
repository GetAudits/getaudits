import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { HostApp } from "../src/App";
import { FakeAuthProvider } from "../src/auth/fake";
import { json, makeAuth, makeFetch, makeLoader, makeMe, MANIFEST } from "./fixtures";

// 009 T30: the tenant's sign-in address, mobile code sign-in, the forced password change and
// verifying a mobile number (FR-009-35 to 37, AC-009-13). Made-up values only.

const TOKENS = { idToken: "id", accessToken: "access", refreshToken: "refresh", expiresIn: 3600 };

function renderHost(
  auth: ReturnType<typeof makeAuth>,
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

/** Answers the sign-in routes, then falls back to the shared stub. */
function signInFetch(methods: unknown, answers: Record<string, Response | (() => Response)> = {}) {
  const base = makeFetch();
  return vi.fn(async (url: string | URL | Request) => {
    const path = String(url);
    for (const [suffix, answer] of Object.entries(answers)) {
      if (path.endsWith(suffix)) return typeof answer === "function" ? answer() : answer.clone();
    }
    if (path.includes("/api/platform/sign-in/")) return json(methods);
    return base(url);
  });
}

function bodyOf(fetchImpl: ReturnType<typeof vi.fn>, suffix: string): unknown {
  const call = fetchImpl.mock.calls.find(([url]) => String(url).endsWith(suffix));
  return call ? JSON.parse(String((call[1] as RequestInit).body)) : undefined;
}

describe("tenant sign-in address", () => {
  it("signs in with a mobile code and keeps the tokens", async () => {
    const user = userEvent.setup();
    const auth = makeAuth(false);
    const fetchImpl = signInFetch(
      { passwordSignIn: true, mobileSignIn: true },
      {
        "/sign-in/code": new Response(null, { status: 202 }),
        "/sign-in/code/answer": json(TOKENS),
      },
    );
    const { container } = renderHost(auth, fetchImpl, "/login/acme");
    await user.type(await screen.findByLabelText(/Mobile number/), "98765 43210");
    expect(await axe(container)).toHaveNoViolations();
    await user.click(screen.getByRole("button", { name: "Send code" }));
    expect(bodyOf(fetchImpl, "/sign-in/code")).toEqual({
      tenantCode: "acme",
      mobileCountryCode: "+91",
      phone: "98765 43210",
    });
    // CodeAnt #424: focus moves to the field the person needs next.
    expect(document.activeElement).toBe(await screen.findByLabelText(/^Code/));
    await user.type(await screen.findByLabelText(/^Code/), "123456");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() => expect(auth.useTokens).toHaveBeenCalledWith(TOKENS));
    expect(bodyOf(fetchImpl, "/sign-in/code/answer")).toMatchObject({
      tenantCode: "acme",
      code: "123456",
    });
    expect(await screen.findByRole("heading", { name: "configuration remote" })).toBeTruthy();
    expect(screen.getByRole("button", { name: /^Account, / })).toBeTruthy();
  });

  it("shows a wrong code and does not sign in", async () => {
    const user = userEvent.setup();
    const auth = makeAuth(false);
    const wrong = () =>
      json({ error: { code: "code_wrong", message: "The code is wrong or has expired" } }, 401);
    const fetchImpl = signInFetch(
      { passwordSignIn: false, mobileSignIn: true },
      { "/sign-in/code": new Response(null, { status: 202 }), "/sign-in/code/answer": wrong },
    );
    renderHost(auth, fetchImpl, "/login/acme");
    await user.type(await screen.findByLabelText(/Mobile number/), "98765 43210");
    await user.click(screen.getByRole("button", { name: "Send code" }));
    await user.type(await screen.findByLabelText(/^Code/), "000000");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("The code is wrong or has expired")).toBeTruthy();
    expect(auth.useTokens).not.toHaveBeenCalled();
    expect(screen.queryByRole("button", { name: "Sign in with email and password" })).toBeNull();
  });

  it("offers only email and password where mobile is off", async () => {
    const user = userEvent.setup();
    const auth = makeAuth(false);
    renderHost(auth, signInFetch({ passwordSignIn: true, mobileSignIn: false }), "/login/acme");
    const button = await screen.findByRole("button", { name: "Sign in with email and password" });
    expect(screen.queryByLabelText(/Mobile number/)).toBeNull();
    await user.click(button);
    expect(auth.signIn).toHaveBeenCalledWith({ returnTo: "/" });
  });

  it("says when the address is not in use", async () => {
    const missing = () => json({ error: { code: "tenant_not_found", message: "no" } }, 404);
    renderHost(makeAuth(false), signInFetch({}, { "/sign-in/nobody": missing }), "/login/nobody");
    expect(await screen.findByText(/This sign-in address is not in use/)).toBeTruthy();
    expect(screen.getByRole("link", { name: "Back to sign in" }).getAttribute("href")).toBe(
      "/login",
    );
  });
});

describe("password expiry and my account", () => {
  function meWith(user: Partial<ReturnType<typeof makeMe>["user"]>, governance = {}) {
    const me = makeMe();
    return makeMe({
      user: { ...me.user, ...user },
      governance: {
        captureAtStart: "off",
        captureAtCompletion: "off",
        stampPhotos: false,
        galleryPhotoDetails: false,
        accuracyMeters: 100,
        dateFormat: "D MMM YYYY",
        passwordSignIn: true,
        mobileSignIn: true,
        minPasswordLength: 10,
        ...governance,
      },
    });
  }

  it("asks for a new password before anything else, then goes on", async () => {
    const user = userEvent.setup();
    let due = true;
    const base = makeFetch();
    const fetchImpl = vi.fn(async (url: string | URL | Request) => {
      const path = String(url);
      if (path.endsWith("/api/platform/me")) return json(meWith({ mustChangePassword: due }));
      if (path.endsWith("/me/password")) {
        due = false;
        return new Response(null, { status: 204 });
      }
      return base(url);
    });
    const { container } = renderHost(makeAuth(), fetchImpl, "/");
    expect(await screen.findByRole("heading", { name: "Change your password" })).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "configuration remote" })).toBeNull();
    expect(await axe(container)).toHaveNoViolations();
    await user.type(screen.getByLabelText(/Current password/), "old-password");
    await user.type(screen.getByLabelText(/^New password(?! again)/), "new-password-1");
    await user.type(screen.getByLabelText(/New password again/), "new-password-2");
    expect(await screen.findByText("The new passwords do not match.")).toBeTruthy();
    await user.clear(screen.getByLabelText(/New password again/));
    await user.type(screen.getByLabelText(/New password again/), "new-password-1");
    await user.click(screen.getByRole("button", { name: "Change password" }));
    expect(bodyOf(fetchImpl, "/me/password")).toEqual({
      currentPassword: "old-password",
      newPassword: "new-password-1",
    });
    expect(await screen.findByRole("heading", { name: "configuration remote" })).toBeTruthy();
  });

  it("verifies my mobile number from my account", async () => {
    const user = userEvent.setup();
    let verified = false;
    const base = makeFetch();
    const fetchImpl = vi.fn(async (url: string | URL | Request) => {
      const path = String(url);
      if (path.endsWith("/api/platform/me"))
        return json(meWith({ phone: "98765 43210", mobileVerified: verified }));
      if (path.endsWith("/me/mobile/code")) return new Response(null, { status: 202 });
      if (path.endsWith("/me/mobile/verify")) {
        verified = true;
        return new Response(null, { status: 204 });
      }
      return base(url);
    });
    const { container } = renderHost(makeAuth(), fetchImpl, "/account");
    expect(await screen.findByRole("heading", { name: "My account" })).toBeTruthy();
    await user.click(await screen.findByRole("button", { name: "Send code" }));
    expect(document.activeElement).toBe(await screen.findByLabelText(/^Code/));
    await user.type(await screen.findByLabelText(/^Code/), "123456");
    expect(await axe(container)).toHaveNoViolations();
    await user.click(screen.getByRole("button", { name: "Verify" }));
    expect(bodyOf(fetchImpl, "/me/mobile/verify")).toEqual({ code: "123456" });
    expect((await screen.findByRole("status")).textContent).toMatch(/is verified/);
  });

  it("hides the mobile section where the tenant does not sign in by mobile", async () => {
    const fetchImpl = vi.fn(async (url: string | URL | Request) =>
      String(url).endsWith("/api/platform/me")
        ? json(meWith({}, { mobileSignIn: false }))
        : String(url).endsWith("/remotes.json")
          ? json(MANIFEST)
          : json({}),
    );
    renderHost(makeAuth(), fetchImpl, "/account");
    expect(await screen.findByRole("heading", { name: "Password" })).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "Mobile number" })).toBeNull();
  });
});

describe("fake sign-in keeps code sign-in tokens", () => {
  it("keeps the token and remembers its subject for a reload", async () => {
    const storage = new Map<string, string>();
    const store = {
      getItem: (k: string) => storage.get(k) ?? null,
      setItem: (k: string, v: string) => void storage.set(k, v),
      removeItem: (k: string) => void storage.delete(k),
    } as unknown as Storage;
    const payload = btoa(JSON.stringify({ sub: "demo-auditor" })).replace(/=+$/, "");
    const token = `h.${payload}.s`;
    const auth = new FakeAuthProvider(
      "http://localhost:1",
      vi.fn() as unknown as typeof fetch,
      store,
    );
    await auth.useTokens({ ...TOKENS, idToken: token, accessToken: token });
    expect(await auth.getAccessToken()).toBe(token);
    expect(storage.get("ga.fake.subject")).toBe("demo-auditor");
  });
});
