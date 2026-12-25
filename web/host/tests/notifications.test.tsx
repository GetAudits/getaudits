import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { HostApp } from "../src/App";
import { UNREAD_POLL_MS } from "../src/notifications/notifications";
import { CONFIG_REMOTE, json, makeAuth, makeLoader, makeMe } from "./fixtures";

// Made-up values only; never recorded account data.
const NOTIFICATIONS_REMOTE = {
  name: "notifications",
  version: "1.0.0",
  entry: "https://app.example.test/remotes/notifications/1.0.0/mf-manifest.json",
  label: "Notifications",
  path: "notifications",
};
const ACTIONS_REMOTE = {
  name: "actions",
  version: "1.0.0",
  entry: "https://app.example.test/remotes/actions/1.0.0/mf-manifest.json",
  label: "Actions",
  path: "actions",
};
const BANNER = { id: "e".repeat(32), message: "System upgrade tonight", startsAt: "2027-01-06T09:00:00Z", endsAt: "2027-01-07T09:00:00Z", frequency: "once" };

type Options = { remotes?: unknown[]; count?: () => number; banners?: unknown[]; ackStatus?: number };

function makeFetch({ remotes = [CONFIG_REMOTE, NOTIFICATIONS_REMOTE], count = () => 3, banners = [BANNER], ackStatus = 204 }: Options = {}) {
  return vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    const path = String(url);
    if (path.endsWith("/remotes.json")) return json({ schema: 1, remotes });
    if (path.endsWith("/api/platform/me")) return json(makeMe());
    if (path.includes("/api/platform/me/access-grant")) return json({ grant: "grant-token", expiresAt: new Date(Date.now() + 600_000).toISOString() });
    if (path.endsWith("/api/notifications/me/unread-count")) return json({ count: count() });
    if (path.endsWith("/api/notifications/me/broadcasts")) return json({ items: banners });
    if (path.endsWith("/acknowledge") && init?.method === "POST") return new Response(null, { status: ackStatus });
    return json({ items: [], total: 0, totalPages: 0, page: 1, size: 20 });
  });
}

function renderHost(fetchImpl: ReturnType<typeof makeFetch>, path = "/configuration", loader = makeLoader()) {
  const utils = render(
    <MemoryRouter initialEntries={[path]}>
      <HostApp auth={makeAuth()} apiBase="" fetchImpl={fetchImpl as unknown as typeof fetch} loader={loader} />
    </MemoryRouter>,
  );
  return { ...utils, loader };
}

const calls = (f: ReturnType<typeof makeFetch>, suffix: string) => f.mock.calls.filter(([u]) => String(u).endsWith(suffix));

afterEach(() => vi.useRealTimers());

describe("unread count (FR-006-36)", () => {
  it("shows the count on the area that holds My notifications (023)", async () => {
    const withPages = {
      ...NOTIFICATIONS_REMOTE,
      pages: [
        { path: "", label: "Inbox" },
        { path: "settings", label: "Settings" },
      ],
    };
    renderHost(makeFetch({ remotes: [CONFIG_REMOTE, withPages] }));
    const nav = await screen.findByRole("navigation", { name: "Main" });
    expect(await within(nav).findByRole("link", { name: "Today, 3 unread" })).toBeTruthy();
    // From inside Today the count is on My notifications itself.
    expect(within(nav).queryByRole("link", { name: "My notifications, 3 unread" })).toBeNull();
  });

  it("shows the count on the Notifications entry, read as unread, with the access grant", async () => {
    const fetchImpl = makeFetch();
    renderHost(fetchImpl);
    const nav = await screen.findByRole("navigation", { name: "Main" });
    const link = await within(nav).findByRole("link", { name: "Notifications, 3 unread" });
    expect(link.getAttribute("href")).toBe("/notifications");
    const [, init] = calls(fetchImpl, "/api/notifications/me/unread-count")[0]!;
    expect(new Headers(init!.headers).get("X-Access-Grant")).toBe("grant-token");
  });

  it("refreshes every minute and when the window regains focus", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let n = 1;
    const fetchImpl = makeFetch({ count: () => n });
    renderHost(fetchImpl);
    await screen.findByRole("link", { name: "Notifications, 1 unread" });
    n = 4;
    await act(async () => {
      vi.advanceTimersByTime(UNREAD_POLL_MS);
    });
    expect(await screen.findByRole("link", { name: "Notifications, 4 unread" })).toBeTruthy();
    n = 0;
    await act(async () => {
      window.dispatchEvent(new Event("focus"));
    });
    expect(await screen.findByRole("link", { name: "Notifications" })).toBeTruthy();
  });

  it("asks nothing when the manifest has no notifications module", async () => {
    const fetchImpl = makeFetch({ remotes: [CONFIG_REMOTE] });
    renderHost(fetchImpl);
    await screen.findByRole("heading", { name: "configuration remote" });
    await new Promise((r) => setTimeout(r, 50));
    expect(calls(fetchImpl, "/api/notifications/me/unread-count")).toHaveLength(0);
    expect(calls(fetchImpl, "/api/notifications/me/broadcasts")).toHaveLength(0);
  });
});

describe("broadcast banner (FR-006-39)", () => {
  it("shows the banner and hides it once acknowledged", async () => {
    const user = userEvent.setup();
    const fetchImpl = makeFetch();
    const { container } = renderHost(fetchImpl);
    const region = await screen.findByRole("region", { name: "Announcements" });
    expect(within(region).getByText("System upgrade tonight")).toBeTruthy();
    expect(await axe(container)).toHaveNoViolations();
    await user.click(within(region).getByRole("button", { name: "Acknowledge: System upgrade tonight" }));
    await waitFor(() => expect(screen.queryByRole("region", { name: "Announcements" })).toBeNull());
    expect(calls(fetchImpl, `/api/notifications/me/broadcasts/${BANNER.id}/acknowledge`)).toHaveLength(1);
  });

  it("keeps the banner and says so when acknowledging fails", async () => {
    const user = userEvent.setup();
    renderHost(makeFetch({ ackStatus: 500 }));
    const region = await screen.findByRole("region", { name: "Announcements" });
    await user.click(within(region).getByRole("button", { name: /Acknowledge/ }));
    expect(await screen.findByText("Could not acknowledge the message. Try again.")).toBeTruthy();
    expect(screen.getByRole("region", { name: "Announcements" })).toBeTruthy();
  });
});

describe("public assignee page (006 plan A21)", () => {
  function pageLoader() {
    const loader = makeLoader();
    loader.loadExposed.mockImplementation(async () => ({
      default: function AssigneePage() {
        return <h1>Your actions</h1>;
      },
    }) as never);
    return loader;
  }

  it("shows only the actions module's assignee page, without sign-in or the shell", async () => {
    const auth = makeAuth(false);
    const loader = pageLoader();
    const fetchImpl = makeFetch({ remotes: [CONFIG_REMOTE, ACTIONS_REMOTE] });
    render(
      <MemoryRouter initialEntries={["/assignee?tenant=abc"]}>
        <HostApp auth={auth} apiBase="" fetchImpl={fetchImpl as unknown as typeof fetch} loader={loader} />
      </MemoryRouter>,
    );
    expect(await screen.findByRole("heading", { name: "Your actions" })).toBeTruthy();
    expect(loader.loadExposed).toHaveBeenCalledWith("actions", "AssigneePage");
    expect(loader.load).not.toHaveBeenCalled();
    expect(screen.queryByRole("navigation", { name: "Main" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Sign in" })).toBeNull();
    expect(calls(fetchImpl, "/api/notifications/me/unread-count")).toHaveLength(0);
  });

  it("says the page is unavailable when the manifest has no actions module", async () => {
    render(
      <MemoryRouter initialEntries={["/assignee"]}>
        <HostApp auth={makeAuth(false)} apiBase="" fetchImpl={makeFetch({ remotes: [CONFIG_REMOTE] }) as unknown as typeof fetch} loader={pageLoader()} />
      </MemoryRouter>,
    );
    expect(await screen.findByText("This page is not available")).toBeTruthy();
  });

  it("refuses an exposed module that is not a component", async () => {
    const loader = makeLoader();
    render(
      <MemoryRouter initialEntries={["/assignee"]}>
        <HostApp auth={makeAuth(false)} apiBase="" fetchImpl={makeFetch({ remotes: [ACTIONS_REMOTE] }) as unknown as typeof fetch} loader={loader} />
      </MemoryRouter>,
    );
    expect(await screen.findByRole("button", { name: /try again/i })).toBeTruthy();
  });
});
