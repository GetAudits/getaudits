import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { HostApp } from "../src/App";
import { json, makeAuth, makeFetch, makeLoader } from "./fixtures";

// 034 T2: forgot password (FR-034-01, 02, 04, 05, 11; AC-034-08). Made-up values only.

const RESET = "/api/platform/sign-in/reset";
const PASSWORD = "/api/platform/sign-in/password";
const TOKENS = { idToken: "id", accessToken: "access", expiresIn: 3600 };
const NEW = "A-new-password-2";
const LINK = `${"a".repeat(32)}.${"b".repeat(43)}`;
const FOUND = {
  email: "asha@example.test",
  passwordRules: [
    { code: "length", text: "At least 8 characters" },
    { code: "upper", text: "A capital letter" },
  ],
};
const problem = (status: number, code: string, message: string) =>
  json({ error: { code, message } }, status);

function start(path: string, answers: Record<string, () => Response> = {}) {
  const auth = { ...makeAuth(false), kind: "cognito" as const };
  const base = makeFetch();
  const fetchImpl = vi.fn(async (...[url]: Parameters<typeof fetch>) => {
    const answer = answers[String(url)];
    return answer ? answer() : base(url);
  });
  // The page reads the browser's own address, which the memory router does not change.
  window.location.hash = path.split("#")[1] ?? "";
  const view = render(
    <MemoryRouter initialEntries={[path]}>
      <HostApp auth={auth} apiBase="" fetchImpl={fetchImpl as unknown as typeof fetch} loader={makeLoader()} />
    </MemoryRouter>,
  );
  const sent = (url: string) =>
    fetchImpl.mock.calls.filter(([u]) => String(u) === url).map(([, init]) => JSON.parse(String(init?.body)));
  return { auth, sent, ...view };
}

afterEach(() => {
  window.location.hash = "";
});

describe("asking for a link", () => {
  it("is reached from sign-in, and never says whether the address has an account", async () => {
    const user = userEvent.setup();
    const { container, sent } = start("/login", { [RESET]: () => new Response(null, { status: 202 }) });
    await user.click(await screen.findByRole("link", { name: "Forgot your password?" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Forgot your password?" })).toBeTruthy();
    expect(await axe(container)).toHaveNoViolations();
    await user.type(screen.getByLabelText(/^Email/), " asha@example.test ");
    await user.click(screen.getByRole("button", { name: "Send the link" }));
    expect((await screen.findByRole("status")).textContent).toContain("If asha@example.test has a GetAudits account");
    expect(sent(RESET)).toEqual([{ email: "asha@example.test" }]);
    expect(await axe(container)).toHaveNoViolations();
  });

  it("goes back to the staff sign-in for staff", async () => {
    const user = userEvent.setup();
    start("/staff/sign-in");
    await user.click(await screen.findByRole("link", { name: "Forgot your password?" }));
    const back = await screen.findByRole("link", { name: "Back to sign in" });
    expect(back.getAttribute("href")).toBe("/staff/sign-in");
  });

  it("says when too many were asked for", async () => {
    const user = userEvent.setup();
    start("/forgot-password", { [RESET]: () => problem(429, "sign_in_busy", "Too many attempts.") });
    await user.type(await screen.findByLabelText(/^Email/), "asha@example.test");
    await user.click(screen.getByRole("button", { name: "Send the link" }));
    expect(await screen.findByText("Too many attempts.")).toBeTruthy();
  });
});

describe("the page behind the link", () => {
  it("ticks off the rules, sets the password and signs in", async () => {
    const user = userEvent.setup();
    const { auth, container, sent } = start(`/reset-password#${LINK}`, {
      [`${RESET}/look`]: () => json(FOUND),
      [`${RESET}/set`]: () => json({ email: FOUND.email }),
      [PASSWORD]: () => json({ tokens: TOKENS }),
    });
    const field = await screen.findByLabelText(/^New password/);
    expect(screen.getByText("For asha@example.test")).toBeTruthy();
    expect(await axe(container)).toHaveNoViolations();
    await user.type(field, "short");
    await user.click(screen.getByRole("button", { name: "Set password and sign in" }));
    expect(await screen.findByText("Choose a password that meets every rule.")).toBeTruthy();
    expect(sent(`${RESET}/set`)).toEqual([]);
    await user.clear(field);
    await user.type(field, NEW);
    expect(screen.getAllByText(", done")).toHaveLength(2);
    await user.click(screen.getByRole("button", { name: "Show password" }));
    expect(field.getAttribute("type")).toBe("text");
    await user.click(screen.getByRole("button", { name: "Set password and sign in" }));
    await waitFor(() => expect(auth.useTokens).toHaveBeenCalledWith(TOKENS));
    expect(sent(`${RESET}/look`)[0]).toEqual({ link: LINK });
    expect(sent(`${RESET}/set`)).toEqual([{ link: LINK, newPassword: NEW }]);
    expect(sent(PASSWORD)).toEqual([{ email: FOUND.email, password: NEW }]);
    expect(await screen.findByRole("button", { name: /^Account, / })).toBeTruthy();
  });

  it("still asks for the second step", async () => {
    const user = userEvent.setup();
    const { auth, sent } = start(`/reset-password#${LINK}`, {
      [`${RESET}/look`]: () => json(FOUND),
      [`${RESET}/set`]: () => json({ email: FOUND.email }),
      [PASSWORD]: () => json({ secondStepSession: "s2" }),
      [`${PASSWORD}/code`]: () => json(TOKENS),
    });
    await user.type(await screen.findByLabelText(/^New password/), NEW);
    await user.click(screen.getByRole("button", { name: "Set password and sign in" }));
    await user.type(await screen.findByLabelText(/^Code from your app/), "123456");
    expect(auth.useTokens).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() => expect(auth.useTokens).toHaveBeenCalledWith(TOKENS));
    expect(sent(`${PASSWORD}/code`)).toEqual([{ email: FOUND.email, session: "s2", code: "123456" }]);
  });

  it("says why sign-in is refused after the password was set", async () => {
    const user = userEvent.setup();
    start(`/reset-password#${LINK}`, {
      [`${RESET}/look`]: () => json(FOUND),
      [`${RESET}/set`]: () => json({ email: FOUND.email }),
      [PASSWORD]: () => problem(403, "sign_in_blocked", "Your licence has expired."),
    });
    await user.type(await screen.findByLabelText(/^New password/), NEW);
    await user.click(screen.getByRole("button", { name: "Set password and sign in" }));
    expect(await screen.findByText("Your licence has expired.")).toBeTruthy();
    expect(screen.getByRole("heading", { level: 1, name: "Your password is changed" })).toBeTruthy();
  });

  it.each([
    ["used", `/reset-password#${LINK}`],
    ["missing", "/reset-password"],
  ])("offers a new link when it is %s", async (_, path) => {
    const { container } = start(path, { [`${RESET}/look`]: () => problem(404, "reset_link_over", "No") });
    expect(await screen.findByRole("heading", { level: 1, name: "This link no longer works" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Ask for a new link" }).getAttribute("href")).toBe("/forgot-password");
    expect(await axe(container)).toHaveNoViolations();
  });
});
