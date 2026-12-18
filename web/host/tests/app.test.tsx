import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { HostApp } from "../src/App";
import { json, makeAuth, makeMe } from "./fixtures";

function renderHost(auth = makeAuth(), fetchImpl = vi.fn(async () => json(makeMe())), path = "/") {
  render(
    <MemoryRouter initialEntries={[path]}>
      <HostApp auth={auth} apiBase="" fetchImpl={fetchImpl as unknown as typeof fetch} />
    </MemoryRouter>,
  );
  return { auth, fetchImpl };
}

describe("host app", () => {
  it("loads /me with the token and shows the shell", async () => {
    const { fetchImpl } = renderHost();
    expect(await screen.findByRole("heading", { name: "Home" })).toBeTruthy();
    const [url, init] = fetchImpl.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/platform/me");
    expect(new Headers(init.headers).get("Authorization")).toBe("Bearer test-token");
    expect(new Headers(init.headers).get("X-Company-Id")).toBeNull();
    expect(screen.getByRole("navigation", { name: "Main" })).toBeTruthy();
  });

  it("sends a signed-out user to sign in, then back to where they were", async () => {
    const user = userEvent.setup();
    renderHost(makeAuth(false), undefined, "/not-allowed");
    const subject = await screen.findByLabelText(/Test user subject/);
    await user.type(subject, "admin");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("heading", { name: "Not allowed" })).toBeTruthy();
  });

  it("signing out emits signed-out and returns to the sign-in page", async () => {
    const user = userEvent.setup();
    const { auth } = renderHost();
    await screen.findByRole("heading", { name: "Home" });
    await user.click(screen.getByRole("button", { name: "Sign out" }));
    expect(auth.signOut).toHaveBeenCalledTimes(1);
    expect(await screen.findByRole("heading", { name: "Sign in to GetAudits" })).toBeTruthy();
  });

  it("explains an unknown user instead of a blank page", async () => {
    const fetchImpl = vi.fn(async () =>
      json({ error: { code: "unknown_user", message: "No user", details: null, requestId: "r" } }, 403),
    );
    renderHost(makeAuth(), fetchImpl);
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("no GetAudits user");
    expect(alert.textContent).toContain("Code: unknown_user");
  });

  it("a user with no companies sees an empty state", async () => {
    renderHost(makeAuth(), vi.fn(async () => json(makeMe({ companies: [] }))));
    expect(await screen.findByText("No companies")).toBeTruthy();
  });

  it("an unknown route shows not found inside the shell", async () => {
    renderHost(undefined, undefined, "/nowhere");
    expect(await screen.findByRole("heading", { name: "Page not found" })).toBeTruthy();
  });

  it("the shell has no axe violations", async () => {
    const { container } = render(
      <MemoryRouter>
        <HostApp auth={makeAuth()} apiBase="" fetchImpl={vi.fn(async () => json(makeMe())) as unknown as typeof fetch} />
      </MemoryRouter>,
    );
    await screen.findByRole("heading", { name: "Home" });
    expect(await axe(container)).toHaveNoViolations();
  });
});
