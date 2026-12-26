import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { HostApp } from "../src/App";
import "../src/shell/account";
import "../src/shell/QrPicture";
import "../src/shell/signIn";
import { json, makeAuth, makeFetch, makeLoader } from "./fixtures";

// 031 T4 (FR-031-07 to 12; AC-031-04, 05): a second step, from the person's side. Made-up keys.

const KEY = "JBSWY3DPEHPK3PXP";
const problem = (status: number, code: string, message: string) => json({ error: { code, message } }, status);

type Me = { secondStepOn: boolean; secondStepRequired: boolean };

function open(path: string, me: Me, reply: (path: string, body: Record<string, unknown>) => Response | undefined) {
  const base = makeFetch();
  const calls: { path: string; body: Record<string, unknown> }[] = [];
  const fetchImpl = vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    const at = String(url);
    if (at.endsWith("/api/platform/me")) {
      const body = (await (await base(url)).json()) as { user: object };
      return json({ ...body, user: { ...body.user, ...me } });
    }
    if (at.includes("/second-step/") || at.includes("/sign-in/")) {
      const body = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : {};
      calls.push({ path: at.split("/api/platform")[1]!, body });
      const answer = reply(at, body);
      if (answer) return answer;
    }
    return base(url);
  });
  const signedIn = !path.startsWith("/login");
  const auth = signedIn ? makeAuth() : { ...makeAuth(false), kind: "cognito" as const };
  const view = render(
    <MemoryRouter initialEntries={[path]}>
      <HostApp auth={auth} apiBase="" fetchImpl={fetchImpl as unknown as typeof fetch} loader={makeLoader()} />
    </MemoryRouter>,
  );
  return { calls, auth, user: userEvent.setup(), ...view };
}

beforeEach(() => localStorage.clear());

describe("setting up a second step", () => {
  const answers = (me: Me) => (path: string, body: Record<string, unknown>) => {
    if (path.endsWith("/begin")) return json({ key: KEY, uri: `otpauth://totp/GetAudits:a@example.test?secret=${KEY}` });
    if (path.endsWith("/confirm")) {
      if (body.code !== "123456") return problem(422, "code_wrong", "The code is wrong.");
      me.secondStepOn = true;
      return new Response(null, { status: 204 });
    }
    return undefined;
  };

  it("shows a picture and a key, and turns on only after a right code", async () => {
    const me = { secondStepOn: false, secondStepRequired: false };
    const { user, container } = open("/account", me, answers(me));
    await user.click(await screen.findByRole("button", { name: "Set up" }));
    expect(await screen.findByRole("img", { name: /Picture to scan/ })).toBeTruthy();
    expect(screen.getByText("JBSW Y3DP EHPK 3PXP")).toBeTruthy();
    expect((await axe(container)).violations).toEqual([]);
    const code = screen.getByRole("textbox", { name: /Code from your app/ });
    await user.type(code, "000000");
    await user.click(screen.getByRole("button", { name: "Turn on" }));
    expect(await screen.findByText("The code is wrong.")).toBeTruthy();
    await user.type(code, "123456");
    await user.click(screen.getByRole("button", { name: "Turn on" }));
    expect(await screen.findByRole("button", { name: "Turn off" })).toBeTruthy();
    expect(screen.queryByText("JBSW Y3DP EHPK 3PXP")).toBeNull();
  });

  it("comes before everything else where the organisation asks for it", async () => {
    const me = { secondStepOn: false, secondStepRequired: true };
    const { user } = open("/account", me, answers(me));
    expect(await screen.findByRole("heading", { name: "Set up your second step" })).toBeTruthy();
    expect(screen.queryByRole("navigation", { name: "Main" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Set up" }));
    await user.type(await screen.findByRole("textbox", { name: /Code from your app/ }), "123456");
    await user.click(screen.getByRole("button", { name: "Turn on" }));
    // On, and it stays on: the organisation's rule leaves no way to turn it off.
    expect(await screen.findByText(/asks you to keep it on/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Turn off" })).toBeNull();
  });
});

describe("turning it off", () => {
  it("takes the password and a code", async () => {
    const me = { secondStepOn: true, secondStepRequired: false };
    const { user, calls } = open("/account", me, () => {
      me.secondStepOn = false;
      return new Response(null, { status: 204 });
    });
    await user.click(await screen.findByRole("button", { name: "Turn off" }));
    await user.type(screen.getByLabelText(/Your password/), "made-up-pass");
    await user.type(screen.getByRole("textbox", { name: /Code from your app/ }), "123456");
    await user.click(screen.getByRole("button", { name: "Turn off" }));
    expect(await screen.findByRole("button", { name: "Set up" })).toBeTruthy();
    expect(calls).toEqual([{ path: "/me/second-step/off", body: { password: "made-up-pass", code: "123456" } }]);
  });
});

describe("signing in with a second step", () => {
  const TOKENS = { idToken: "id", accessToken: "access", expiresIn: 3600 };
  const off = { secondStepOn: true, secondStepRequired: false };

  it("asks for the code after the password, and starts again when the sign-in has expired", async () => {
    let expired = true;
    const { user, calls, auth, container } = open("/login", off, (path, body) => {
      if (path.endsWith("/sign-in/password")) return json({ secondStepSession: "s1" });
      if (path.endsWith("/password/code")) {
        if (body.code === "000000") return problem(401, "code_wrong", "The code is wrong. Try the next one.");
        if (expired) return problem(401, "sign_in_expired", "This sign-in has expired. Start again.");
        return json(TOKENS);
      }
      return undefined;
    });
    const signIn = async () => {
      await user.click(screen.getByRole("button", { name: "Sign in" }));
      return screen.findByRole("textbox", { name: /Code from your app/ });
    };
    await user.type(await screen.findByLabelText(/Email/), "a@example.test");
    await user.type(screen.getByLabelText(/Password/), "made-up-pass");
    await user.type(await signIn(), "000000");
    expect((await axe(container)).violations).toEqual([]);
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText(/Try the next one/)).toBeTruthy();
    await user.type(screen.getByRole("textbox", { name: /Code from your app/ }), "123456");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText(/has expired/)).toBeTruthy();
    expired = false;
    await user.type(await signIn(), "123456");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    await vi.waitFor(() => expect(auth.useTokens).toHaveBeenCalledWith(TOKENS));
    expect(calls.at(-1)!.body).toEqual({ email: "a@example.test", session: "s1", code: "123456" });
  });
});
