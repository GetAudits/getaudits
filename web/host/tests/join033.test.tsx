import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { HostApp } from "../src/App";
import { json, makeAuth, makeFetch, makeLoader, makeMe, MANIFEST } from "./fixtures";

// 033 T4: the host opens the joining module's page outside sign-in, and signs the new person in
// itself (FR-033-04). Made-up values only.

const JOINING = { name: "joining", version: "0.1.0", entry: "https://app.example.test/remotes/joining/0.1.0/mf-manifest.json", label: "Invitations", path: "joining" };
const TOKENS = { accessToken: "made-up", refreshToken: "made-up", expiresIn: 3600 };
const JOINED = { email: "ines@example.test", password: "Kitchen#2027", kind: "person" };

type PageProps = { signedInAs: string | null; onSignOut: () => void; onJoined: (j: typeof JOINED) => void };

function Page({ signedInAs, onSignOut, onJoined }: PageProps) {
  return (
    <>
      <p>Signed in as {signedInAs ?? "nobody"}</p>
      <button onClick={onSignOut}>Sign out</button>
      <button onClick={() => onJoined(JOINED)}>Join</button>
      <button onClick={() => onJoined({ ...JOINED, kind: "staff" })}>Join the team</button>
    </>
  );
}

function open({ signedIn = false, listed = true, answer = () => json({ tokens: TOKENS }) } = {}) {
  const auth = makeAuth(signedIn);
  const me = makeMe();
  const base = makeFetch({ me: { ...me, user: { ...me.user, email: "tomas@example.test" } }, manifest: listed ? { schema: 1, remotes: [JOINING] } : MANIFEST });
  const fetchImpl = vi.fn(async (url: string | URL | Request, init?: RequestInit) => (String(url).endsWith("/sign-in/password") ? answer() : (void init, base(url))));
  const loader = { ...makeLoader(), loadExposed: vi.fn(async () => ({ default: Page })) };
  const Where = () => {
    const { pathname, search } = useLocation();
    return <output data-testid="where">{pathname + search}</output>;
  };
  render(
    <MemoryRouter initialEntries={["/join"]}>
      <HostApp auth={auth} apiBase="" fetchImpl={fetchImpl as unknown as typeof fetch} loader={loader as never} />
      <Where />
    </MemoryRouter>,
  );
  return { auth, fetchImpl, loader, user: userEvent.setup() };
}

describe("the invitation route", () => {
  it("opens the joining module's page without sign-in, then signs the person in", async () => {
    const { auth, fetchImpl, loader, user } = open();
    await user.click(await screen.findByRole("button", { name: "Join" }));
    await waitFor(() => expect(screen.getByTestId("where").textContent).toBe("/joining/welcome?as=person"));
    expect(loader.loadExposed).toHaveBeenCalledWith("joining", "JoinPage");
    expect(auth.useTokens).toHaveBeenCalledWith(TOKENS);
    const sent = fetchImpl.mock.calls.find(([url]) => String(url).endsWith("/sign-in/password"))!;
    expect(JSON.parse(String(sent[1]!.body))).toEqual({ email: JOINED.email, password: JOINED.password });
  });

  it("offers the sign-in page when the account is made but signing in fails", async () => {
    const { user, auth } = open({ answer: () => json({ error: { code: "x", message: "Try later." } }, 503) });
    await user.click(await screen.findByRole("button", { name: "Join" }));
    expect((await screen.findByRole("link", { name: "Sign in" })).getAttribute("href")).toBe("/login");
    expect(auth.useTokens).not.toHaveBeenCalled();
  });

  it("offers a colleague of GetAudits the staff sign-in page instead", async () => {
    const { user } = open({ answer: () => json({ error: { code: "x", message: "Try later." } }, 503) });
    await user.click(await screen.findByRole("button", { name: "Join the team" }));
    expect((await screen.findByRole("link", { name: "Sign in" })).getAttribute("href")).toBe("/staff/sign-in");
  });

  it("tells the page who is signed in, and signs them out when asked", async () => {
    const { user, auth } = open({ signedIn: true });
    expect(await screen.findByText("Signed in as tomas@example.test")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Sign out" }));
    expect(await screen.findByText("Signed in as nobody")).toBeTruthy();
    expect(auth.signOut).toHaveBeenCalled();
  });

  it("says so when the module is not there", async () => {
    open({ listed: false });
    expect(await screen.findByText("This page is not available")).toBeTruthy();
  });
});
