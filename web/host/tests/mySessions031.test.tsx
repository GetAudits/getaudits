import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { HostApp } from "../src/App";
import "../src/shell/account";
import "../src/shell/signIn";
import { makeAuth, makeFetch, makeLoader } from "./fixtures";

// 031 T2 (FR-031-02; AC-031-01): a person's own sessions in My account.

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const session = (id: string, device: string, current = false) => ({
  id,
  device,
  country: current ? null : "PT",
  lastSeenAt: "2026-12-26T09:00:00Z",
  current,
});

function open(reply?: (path: string) => Response | undefined) {
  let rows = [session("a", "Chrome on Windows", true), session("b", "Safari on iPhone"), session("c", "Edge on Windows")];
  const base = makeFetch();
  const calls: string[] = [];
  const fetchImpl = vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    const path = String(url);
    const own = path.startsWith("/api/platform/me/sessions");
    if (own) calls.push(`${init?.method ?? "GET"} ${path}`);
    const special = own ? reply?.(path) : undefined;
    if (special) return special;
    if (path === "/api/platform/me/sessions") return json(rows);
    if (path.endsWith("/end-others")) {
      rows = rows.filter((s) => s.current);
      return json({ ended: 2 });
    }
    if (own) {
      rows = rows.filter((s) => !path.includes(`/${s.id}/end`));
      return json({ ended: 1 });
    }
    return base(url);
  });
  const auth = makeAuth();
  const view = render(
    <MemoryRouter initialEntries={["/account"]}>
      <HostApp auth={auth} apiBase="" fetchImpl={fetchImpl as unknown as typeof fetch} loader={makeLoader()} />
    </MemoryRouter>,
  );
  return { auth, calls, user: userEvent.setup(), ...view };
}

beforeEach(() => localStorage.clear());

describe("where I am signed in", () => {
  it("ends a lost phone and leaves this device", async () => {
    const { user, calls, container } = open();
    await user.click(await screen.findByRole("button", { name: "End session on Safari on iPhone" }));
    expect(await screen.findByText("Safari on iPhone is signed out.")).toBeTruthy();
    expect(calls).toContain("POST /api/platform/me/sessions/b/end");
    expect(screen.queryByRole("button", { name: "End session on Safari on iPhone" })).toBeNull();
    expect(screen.queryByRole("button", { name: "End session on Chrome on Windows" })).toBeNull();
    expect(screen.getByText("This device")).toBeTruthy();
    expect(await axe(container)).toHaveNoViolations();
  });

  it("ends every other session at once", async () => {
    const { user, calls } = open();
    await user.click(await screen.findByRole("button", { name: "End all other sessions" }));
    expect(await screen.findByText("Every other device is signed out.")).toBeTruthy();
    expect(calls).toContain("POST /api/platform/me/sessions/end-others");
    expect(screen.queryByRole("button", { name: "End all other sessions" })).toBeNull();
  });

  it("shows the sign-in page when this session was ended elsewhere", async () => {
    const { auth } = open(() => json({ error: { code: "signed_out", message: "Sign in to continue" } }, 401));
    await vi.waitFor(() => expect(auth.signOut).toHaveBeenCalled());
  });
});
