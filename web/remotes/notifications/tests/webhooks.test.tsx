import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import App from "../src/App";
import { SETTINGS } from "../src/features";
import { attemptText, webhookProblems, type AttemptOut, type WebhookOut } from "../src/webhooks/webhooksApi";
import { expectNoAxeViolations } from "./a11y";
import { hex, json, problem, type Call } from "./fakeNotifications";
import { setup } from "./render";

const W = "/api/notifications/webhooks";
const AT = "2027-01-06T09:00:00Z";
const EVENTS = [
  { kind: "audit.submitted", label: "Audit submitted" },
  { kind: "action.changed", label: "Action changed" },
];
const SECRET = `whsec_${"ab".repeat(32)}`;

function webhook(n: number, over: Partial<WebhookOut> = {}): WebhookOut {
  return {
    id: hex(900 + n),
    name: `Receiver ${n}`,
    url: `https://hooks.example.test/${n}`,
    events: ["audit.submitted"],
    status: "active",
    pausedReason: null,
    secretHint: "9f3c",
    consecutiveFailures: 0,
    lastAttemptAt: AT,
    lastStatusCode: 200,
    ownerName: "Ada Lovelace",
    createdAt: AT,
    updatedAt: AT,
    ...over,
  };
}

function attempt(n: number, over: Partial<AttemptOut> = {}): AttemptOut {
  return {
    id: hex(1000 + n),
    deliveryId: hex(1100 + n),
    eventId: hex(1200 + n),
    eventKind: "audit.submitted",
    at: AT,
    attempt: 1,
    ok: true,
    statusCode: 200,
    error: null,
    durationMs: 120,
    deliveryState: "delivered",
    test: false,
    ...over,
  };
}

/** An in-memory webhooks API in front of the shared fake. */
function webhooksApi(start: WebhookOut[] = [webhook(1)], log: AttemptOut[] = [attempt(1)]) {
  const all = start.map((w) => ({ ...w }));
  return (c: Call): Response | undefined => {
    const p = c.path;
    if (!p.startsWith(W)) return undefined;
    if (p === `${W}/events`) return json(200, EVENTS);
    if (p === W && c.method === "GET") {
      const archived = c.query.get("archived") === "true";
      return json(200, { items: all.filter((w) => (w.status === "archived") === archived) });
    }
    if (p === W && c.method === "POST") {
      if (String(c.body.url).includes("10.0.0.1")) return problem(422, "private_address", "That address is on a private network.", { field: "url" });
      const made = webhook(all.length + 5, { ...(c.body as Partial<WebhookOut>), status: c.body.active ? "active" : "paused", lastAttemptAt: null, lastStatusCode: null });
      all.push(made);
      return json(201, { webhook: made, secret: SECRET });
    }
    const one = p.match(/^\/api\/notifications\/webhooks\/([0-9a-f]{32})(\/[a-z-]+)?$/);
    const found = one && all.find((w) => w.id === one[1]);
    if (!one || !found) return problem(404, "not_found", "Not found");
    switch (one[2]) {
      case undefined:
        if (c.method === "PUT") Object.assign(found, c.body, { status: c.body.active ? "active" : "paused" });
        return json(200, found);
      case "/archive":
        found.status = "archived";
        return json(200, found);
      case "/restore":
        found.status = "paused";
        return json(200, found);
      case "/rotate-secret":
        return json(200, { secret: SECRET, secretHint: "abab" });
      case "/test":
        return json(200, attempt(9, { test: true, eventKind: "webhook.test", ok: false, statusCode: 500, deliveryState: "given_up" }));
      case "/deliveries":
        return json(200, { items: log, page: 1, size: 25, total: log.length, totalPages: 1 });
      default:
        return problem(404, "not_found", "Not found");
    }
  };
}

describe("webhooks", () => {
  it("lists webhooks with their address, events, status and last try, without axe violations", async () => {
    const paused = webhook(2, { status: "paused", pausedReason: "failures", lastStatusCode: 503 });
    const { view } = setup(<App />, { path: "/notifications/webhooks", override: webhooksApi([webhook(1), paused]) });
    const table = await screen.findByRole("table", { name: "Active webhooks" });
    const row = await within(table).findByRole("row", { name: /Receiver 1/ });
    expect(within(row).getByText("https://hooks.example.test/1")).toBeTruthy();
    expect(within(row).getByText("Audit submitted")).toBeTruthy();
    expect(within(row).getByText("Active")).toBeTruthy();
    expect(within(table).getByText("Paused after 20 failed tries")).toBeTruthy();
    await expectNoAxeViolations(view.container);
  });

  it("adds a webhook and shows its secret once", async () => {
    const { fake, user } = setup(<App />, { path: "/notifications/webhooks", override: webhooksApi([]) });
    await user.click(await screen.findByRole("button", { name: "Add webhook" }));
    const dialog = await screen.findByRole("dialog", { name: "Add webhook" });
    await user.type(within(dialog).getByLabelText(/^Name/), "Data warehouse");
    await user.type(within(dialog).getByLabelText(/^Address/), "https://hooks.example.test/in");
    await user.click(within(dialog).getByLabelText(/Action changed/));
    await user.click(within(dialog).getByRole("button", { name: "Add webhook" }));
    const shown = await screen.findByRole("dialog", { name: "Secret for Data warehouse" });
    expect((within(shown).getByLabelText("Secret") as HTMLInputElement).value).toBe(SECRET);
    expect(within(shown).getByText(/it is not shown again/)).toBeTruthy();
    expect(fake.lastBody("POST", W)).toEqual({ name: "Data warehouse", url: "https://hooks.example.test/in", events: ["action.changed"], active: true });
    // Copy says whether it worked, and what to do when it did not (CodeAnt on #421).
    await user.click(within(shown).getByRole("button", { name: "Copy secret" }));
    expect(within(shown).getByRole("status").textContent).toBe("Secret copied.");
    await expect(navigator.clipboard.readText()).resolves.toBe(SECRET);
    vi.spyOn(navigator.clipboard, "writeText").mockRejectedValueOnce(new Error("denied"));
    await user.click(within(shown).getByRole("button", { name: "Copy secret" }));
    expect(within(shown).getByRole("status").textContent).toBe("Could not copy. Select the secret above and copy it yourself.");
    await user.click(within(shown).getByRole("button", { name: "Done" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(screen.queryByDisplayValue(SECRET)).toBeNull();
    expect(await screen.findByRole("link", { name: "Data warehouse" })).toBeTruthy();
  });

  it("checks the form before sending, and puts a refused address on its field", async () => {
    const { fake, user } = setup(<App />, { path: "/notifications/webhooks", override: webhooksApi([]) });
    await user.click(await screen.findByRole("button", { name: "Add webhook" }));
    const dialog = await screen.findByRole("dialog", { name: "Add webhook" });
    await user.click(within(dialog).getByRole("button", { name: "Add webhook" }));
    expect(within(dialog).getAllByText("Enter a name.").length).toBeGreaterThan(0);
    expect(within(dialog).getAllByText("Choose at least one event.").length).toBeGreaterThan(0);
    expect(fake.calls.some((c) => c.method === "POST")).toBe(false);

    await user.type(within(dialog).getByLabelText(/^Name/), "Inside");
    await user.type(within(dialog).getByLabelText(/^Address/), "https://10.0.0.1/hook");
    await user.click(within(dialog).getByLabelText(/Audit submitted/));
    await user.click(within(dialog).getByRole("button", { name: "Add webhook" }));
    const address = within(dialog).getByLabelText(/^Address/);
    await waitFor(() => expect(address.getAttribute("aria-invalid")).toBe("true"));
    expect(within(dialog).getAllByText("That address is on a private network.").length).toBeGreaterThan(0);
  });

  it("sends a test and says how it went", async () => {
    const { fake, user } = setup(<App />, { path: "/notifications/webhooks", override: webhooksApi() });
    await user.click(await screen.findByRole("button", { name: "Actions for Receiver 1" }));
    await user.click(await screen.findByRole("button", { name: "Send test to Receiver 1" }));
    expect(await screen.findByText("Test to Receiver 1: Failed (500)")).toBeTruthy();
    expect(fake.calls.some((c) => c.method === "POST" && c.path === `${W}/${hex(901)}/test`)).toBe(true);
  });

  it("shows the delivery log, and rotates the secret after confirming", async () => {
    const log = [attempt(1), attempt(2, { ok: false, statusCode: null, error: "timed out", attempt: 3, deliveryState: "pending" })];
    const { fake, user, view } = setup(<App />, { path: `/notifications/webhooks/${hex(901)}`, override: webhooksApi([webhook(1)], log) });
    const table = await screen.findByRole("table", { name: "Delivery log" });
    expect(within(table).getByText("Delivered (200)")).toBeTruthy();
    expect(within(table).getByText("Failed: timed out")).toBeTruthy();
    expect(within(table).getByText("Will try again")).toBeTruthy();
    expect(screen.getByText(/Ends in 9f3c/)).toBeTruthy();
    await expectNoAxeViolations(view.container);

    await user.click(screen.getByRole("button", { name: "Rotate secret" }));
    const confirm = await screen.findByRole("dialog", { name: "Rotate the secret of Receiver 1?" });
    await user.click(within(confirm).getByRole("button", { name: "Rotate secret" }));
    const shown = await screen.findByRole("dialog", { name: "Secret for Receiver 1" });
    expect((within(shown).getByLabelText("Secret") as HTMLInputElement).value).toBe(SECRET);
    expect(fake.calls.some((c) => c.method === "POST" && c.path === `${W}/${hex(901)}/rotate-secret`)).toBe(true);
  });

  it("pauses a webhook from Change", async () => {
    const { fake, user } = setup(<App />, { path: "/notifications/webhooks", override: webhooksApi() });
    await user.click(await screen.findByRole("button", { name: "Actions for Receiver 1" }));
    await user.click(await screen.findByRole("button", { name: "Change Receiver 1" }));
    const dialog = await screen.findByRole("dialog", { name: "Change Receiver 1" });
    await user.click(within(dialog).getByLabelText(/^Active/));
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(fake.lastBody("PUT", `${W}/${hex(901)}`)).toMatchObject({ active: false });
    expect(await screen.findByText("Paused")).toBeTruthy();
  });

  it("offers a viewer no add, change, test or rotate", async () => {
    setup(<App />, { path: "/notifications/webhooks", features: { "feat:notifications_admin": [SETTINGS.view] }, override: webhooksApi() });
    await screen.findByRole("table", { name: "Active webhooks" });
    expect(screen.queryByRole("button", { name: "Add webhook" })).toBeNull();
    expect(screen.queryByRole("button", { name: /^Change|^Send test/ })).toBeNull();
  });

  it("hides Webhooks without the settings feature", async () => {
    setup(<App />, { path: "/notifications/webhooks", features: {}, override: webhooksApi() });
    expect(await screen.findByText("No access")).toBeTruthy();
  });
});

describe("webhook wording", () => {
  it("describes tries and checks the form like the service", () => {
    expect(attemptText(attempt(1))).toBe("Delivered (200)");
    expect(attemptText(attempt(1, { ok: false, statusCode: 410 }))).toBe("Failed (410)");
    expect(webhookProblems({ name: "x", url: "http://a.test", events: ["audit.submitted"] }).url).toBe("The address must start with https://");
    expect(webhookProblems({ name: "x", url: "https://a.test", events: ["audit.submitted"] })).toEqual({});
  });
});
