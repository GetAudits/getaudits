import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import App from "../src/App";
import { safeLink } from "../src/inbox/InboxPage";
import { expectNoAxeViolations } from "./a11y";
import { item, problem } from "./fakeNotifications";
import { setup } from "./render";

describe("my notifications", () => {
  it("lists items newest first with unread marked, and opens the thing an item is about", async () => {
    const { fake, user } = setup(<App />, { items: [item(1), item(2, { read: true, link: null })], features: {} });
    const list = await screen.findByRole("list", { name: "Notifications" });
    const rows = within(list).getAllByRole("listitem");
    expect(rows).toHaveLength(2);
    expect(within(rows[0]!).getByText("Unread")).toBeTruthy();
    expect(within(rows[1]!).queryByText("Unread")).toBeNull();
    // An item without a link is shown as text.
    expect(within(rows[1]!).queryByRole("link")).toBeNull();
    await user.click(within(rows[0]!).getByRole("link", { name: "Action 1 assigned to you" }));
    expect(await screen.findByText("Left the module")).toBeTruthy();
    await waitFor(() => expect(fake.called("POST", `/api/notifications/me/notifications/${item(1).id}/read`)).toHaveLength(1));
  });

  it("marks one item read, then all, and filters to unread", async () => {
    const { fake, user, host } = setup(<App />, { items: [item(1), item(2), item(3, { read: true })], features: {} });
    let changed = 0;
    host.on("notifications-changed", () => (changed += 1));
    await user.click(await screen.findByRole("button", { name: "Mark Action 1 assigned to you as read" }));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Mark Action 1 assigned to you as read" })).toBeNull());
    await user.click(screen.getByRole("button", { name: "Mark all as read" }));
    expect(await screen.findByText("1 notification marked as read")).toBeTruthy();
    expect(fake.called("POST", "/api/notifications/me/notifications/read-all")).toHaveLength(1);
    // The host refreshes its unread count after each change (006 T27).
    expect(changed).toBe(2);
    await user.click(screen.getByLabelText("Unread only"));
    expect(await screen.findByText("No unread notifications")).toBeTruthy();
    expect(fake.calls.some((c) => c.path === "/api/notifications/me/notifications" && c.query.get("unread") === "true")).toBe(true);
  });

  it("shows an error panel with retry when the list fails", async () => {
    let fail = true;
    const { user } = setup(<App />, {
      features: {},
      override: (c) => (c.path === "/api/notifications/me/notifications" && fail ? problem(500, "boom", "Broken") : undefined),
    });
    expect(await screen.findByText("Could not load your notifications")).toBeTruthy();
    fail = false;
    await user.click(screen.getByRole("button", { name: /try again/i }));
    expect(await screen.findByText("No notifications yet")).toBeTruthy();
  });

  it("opens only paths inside GetAudits", () => {
    expect(safeLink("/actions/1")).toBe("/actions/1");
    expect(safeLink("//evil.test/x")).toBeNull();
    expect(safeLink("https://evil.test")).toBeNull();
    expect(safeLink(null)).toBeNull();
  });

  it("has no accessibility violations", async () => {
    const { view } = setup(<App />, { items: [item(1)], features: {} });
    await screen.findByRole("list", { name: "Notifications" });
    await expectNoAxeViolations(view.container);
  });
});

describe("my preferences", () => {
  it("turns a user-controlled notification off and back on", async () => {
    const { fake, user } = setup(<App />, { path: "/notifications/preferences", features: {} });
    const box = await screen.findByLabelText("Action assigned (Actions)");
    expect((box as HTMLInputElement).checked).toBe(true);
    await user.click(box);
    expect(await screen.findByText("Action assigned turned off")).toBeTruthy();
    expect(fake.lastBody("PUT", "/api/notifications/me/preferences/action_assigned")).toEqual({ on: false });
  });

  it("says so when the administrator stopped letting people turn it off", async () => {
    const { user } = setup(<App />, {
      path: "/notifications/preferences",
      features: {},
      override: (c) => (c.method === "PUT" ? problem(409, "not_user_controlled", "Not user controlled") : undefined),
    });
    await user.click(await screen.findByLabelText("Action assigned (Actions)"));
    expect(await screen.findByText("Action assigned can no longer be turned off by you.")).toBeTruthy();
  });

  it("has no accessibility violations", async () => {
    const { view } = setup(<App />, { path: "/notifications/preferences", features: {} });
    await screen.findByLabelText("Action assigned (Actions)");
    await expectNoAxeViolations(view.container);
  });
});

describe("module navigation", () => {
  it("shows settings links only to those who hold them and guards the routes", async () => {
    setup(<App />, { features: {}, path: "/notifications/templates" });
    const nav = screen.getByRole("navigation", { name: "Notifications" });
    expect(within(nav).getAllByRole("link").map((l) => l.textContent)).toEqual(["My notifications", "My preferences"]);
    expect(screen.getByText("No access")).toBeTruthy();
  });

  it("shows every area to an administrator", async () => {
    setup(<App />);
    const nav = screen.getByRole("navigation", { name: "Notifications" });
    expect(within(nav).getAllByRole("link")).toHaveLength(10);
    expect(within(nav).getByRole("link", { name: "Webhooks" }).getAttribute("href")).toBe("/notifications/webhooks");
    expect(within(nav).getByRole("link", { name: "Distribution rules" }).getAttribute("href")).toBe("/notifications/rules");
    await screen.findByRole("heading", { name: "My notifications" });
  });
});
