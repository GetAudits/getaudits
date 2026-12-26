import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider, type ApiClient } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { REQUIRED_FEATURES } from "../src/features";
import { SessionsPage } from "../src/sessions/SessionsPage";

// 031 T2 (FR-031-03 to 05; AC-031-06): Who is signed in.

const json = (body: unknown) =>
  new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
const row = (id: string, name: string, extra = {}) => ({
  id,
  userId: `u-${id}`,
  name,
  email: `${id}@example.test`,
  isOwner: false,
  device: "Safari on iPhone",
  country: "PT",
  startedAt: "2026-12-26T08:00:00Z",
  lastSeenAt: "2026-12-26T09:00:00Z",
  status: "active",
  current: false,
  canEnd: true,
  ...extra,
});

function setup() {
  const calls: string[] = [];
  const apiClient: ApiClient = {
    async fetch(path, init = {}) {
      const method = (init.method ?? "GET").toUpperCase();
      calls.push(`${method} ${path}`);
      if (method === "POST") return json({ ended: 1 });
      const items = [row("ann", "Ann Field"), row("own", "Olu Owner", { isOwner: true, canEnd: false, country: null })];
      return json({ items, total: 2, totalPages: 1, page: 1, size: 20 });
    },
  };
  const host = createFakeHost({ features: REQUIRED_FEATURES, apiClient }).host();
  const view = render(
    <MemoryRouter>
      <HostProvider value={host}>
        <ToastProvider>
          <SessionsPage />
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { calls, user: userEvent.setup(), ...view };
}

describe("Who is signed in", () => {
  it("ends one session after asking, and offers nothing on an Owner's", async () => {
    const { user, calls, container } = setup();
    const menu = await screen.findByRole("button", { name: "Actions for Ann Field, Safari on iPhone" });
    expect(screen.queryByRole("button", { name: /Actions for Olu Owner/ })).toBeNull();
    expect(screen.getByText("Portugal")).toBeTruthy();
    expect(await axe(container)).toHaveNoViolations();
    await user.click(menu);
    await user.click(screen.getByRole("button", { name: "End this session" }));
    const dialog = screen.getByRole("dialog", { name: "End this session?" });
    expect(within(dialog).getByText(/up to 5 minutes/)).toBeTruthy();
    expect(calls.some((c) => c.startsWith("POST"))).toBe(false);
    await user.click(within(dialog).getByRole("button", { name: "End session" }));
    expect(await screen.findByText("Session ended")).toBeTruthy();
    expect(calls).toContain("POST /api/platform/sessions/ann/end");
  });

  it("signs a person out everywhere", async () => {
    const { user, calls } = setup();
    await user.click(await screen.findByRole("button", { name: "Actions for Ann Field, Safari on iPhone" }));
    await user.click(screen.getByRole("button", { name: "Sign out everywhere" }));
    const dialog = screen.getByRole("dialog", { name: "Sign Ann Field out everywhere?" });
    await user.click(within(dialog).getByRole("button", { name: "Sign out everywhere" }));
    expect(await screen.findByText("Ann Field is signed out everywhere")).toBeTruthy();
    expect(calls).toContain("POST /api/platform/users/u-ann/sessions/end");
  });

  it("shows ended sessions when asked", async () => {
    const { user, calls } = setup();
    await screen.findByText("Ann Field");
    await user.click(screen.getByRole("button", { name: "Ended" }));
    await screen.findByText("Ann Field");
    expect(calls.some((c) => c.includes("status=ended"))).toBe(true);
  });
});
