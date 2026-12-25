import { screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../src/App";
import { acknowledgedText, broadcastProblems, fromLocalInput, toLocalInput } from "../src/broadcasts/BroadcastsPage";
import { deliveryQuery } from "../src/deliveries/DeliveriesPage";
import { failableQuestions } from "../src/shared/picks";
import { emailList, recipientProblem } from "../src/shared/RecipientsField";
import { expectNoAxeViolations } from "./a11y";
import { broadcast, PICKS, VERSION } from "./fakeNotifications";
import { setup } from "./render";

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("delivery log", () => {
  it("lists what was sent with the status and reason, and filters by status and period", async () => {
    const { fake, user } = setup(<App />, { path: "/notifications/deliveries" });
    const row = await screen.findByRole("row", { name: /Ada Lovelace/ });
    expect(within(row).getByText("Bounced")).toBeTruthy();
    expect(within(row).getByText("Mailbox full")).toBeTruthy();
    expect(within(row).getByText("Email")).toBeTruthy();
    expect(fake.calls.find((c) => c.path === "/api/notifications/deliveries")?.query.get("period")).toBe("30");
    await user.click(screen.getByRole("button", { name: "Bounced" }));
    await user.selectOptions(screen.getByLabelText("Period"), "7");
    await waitFor(() => {
      const last = fake.called("GET", "/api/notifications/deliveries").at(-1)!;
      expect(last.query.get("status")).toBe("bounced");
      expect(last.query.get("period")).toBe("7");
      expect(last.query.get("page")).toBe("1");
    });
  });

  it("exports the filtered log as CSV through the host", async () => {
    const created = vi.fn(() => "blob:test");
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: created, revokeObjectURL: vi.fn() }));
    const { fake, user } = setup(<App />, { path: "/notifications/deliveries" });
    await screen.findByRole("row", { name: /Ada Lovelace/ });
    await user.selectOptions(screen.getByLabelText("Channel"), "email");
    await user.click(screen.getByRole("button", { name: "Export CSV" }));
    await waitFor(() => expect(created).toHaveBeenCalled());
    const call = fake.called("GET", "/api/notifications/deliveries/export")[0]!;
    expect(call.query.get("channel")).toBe("email");
    expect(call.query.get("period")).toBe("30");
  });

  it("sends only the set filters", () => {
    expect(deliveryQuery({ feature: "", channel: "", status: "failed", period: "90", search: "  ada " })).toEqual({ period: "90", status: "failed", search: "ada" });
  });

  it("has no accessibility violations", async () => {
    const { view } = setup(<App />, { path: "/notifications/deliveries" });
    await screen.findByRole("row", { name: /Ada Lovelace/ });
    await expectNoAxeViolations(view.container);
  });
});

describe("channels", () => {
  it("shows whether each channel is enabled and how many notifications use it", async () => {
    const { view } = setup(<App />, { path: "/notifications/channels" });
    const email = await screen.findByRole("row", { name: /Email/ });
    expect(within(email).getByText("Not set up")).toBeTruthy();
    expect(within(email).getByText("4 notifications")).toBeTruthy();
    expect(within(screen.getByRole("row", { name: /In-app/ })).getByText("11 notifications")).toBeTruthy();
    await expectNoAxeViolations(view.container);
  });
});

describe("broadcasts", () => {
  it("lists status, audience and the share acknowledged", async () => {
    setup(<App />, { path: "/notifications/broadcasts", broadcasts: [broadcast(1), broadcast(2, { audienceSize: null, acknowledgedPercent: null, audience: { roles: [PICKS.roles[0]!.id], locationIds: [] } })] });
    const first = await screen.findByRole("row", { name: /Maintenance 1/ });
    expect(within(first).getByText("75% (3 of 4)")).toBeTruthy();
    expect(within(first).getByText("Everyone")).toBeTruthy();
    expect(within(first).getByText("Showing now")).toBeTruthy();
    const second = screen.getByRole("row", { name: /Maintenance 2/ });
    expect(within(second).getByText("3 acknowledged (audience size unavailable)")).toBeTruthy();
    expect(within(second).getByText("1 roles, 0 locations")).toBeTruthy();
  });

  it("adds a daily broadcast for a role, sending UTC times", async () => {
    const { fake, user } = setup(<App />, { path: "/notifications/broadcasts" });
    await user.click(await screen.findByRole("button", { name: "Add broadcast" }));
    const dialog = await screen.findByRole("dialog", { name: "Add broadcast" });
    await user.type(within(dialog).getByLabelText(/^Message/), "System upgrade tonight");
    const start = within(dialog).getByLabelText(/^Starts/) as HTMLInputElement;
    const end = within(dialog).getByLabelText(/^Ends/) as HTMLInputElement;
    await user.clear(start);
    await user.type(start, "2027-02-01T09:00");
    await user.clear(end);
    await user.type(end, "2027-02-02T09:00");
    await user.selectOptions(within(dialog).getByLabelText("Frequency"), "daily");
    await user.click(within(dialog).getByRole("checkbox", { name: "Area manager" }));
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(fake.lastBody("POST", "/api/notifications/broadcasts")).toEqual({
      message: "System upgrade tonight",
      startsAt: new Date("2027-02-01T09:00").toISOString(),
      endsAt: new Date("2027-02-02T09:00").toISOString(),
      frequency: "daily",
      audience: { roles: [PICKS.roles[0]!.id], locationIds: [] },
    });
  });

  it("refuses an end before the start", () => {
    expect(broadcastProblems({ message: "x", startsAt: "2027-02-02T09:00", endsAt: "2027-02-01T09:00", frequency: "once", roles: [], locationIds: [] }).endsAt).toBe("The end must be after the start.");
    expect(broadcastProblems({ message: "", startsAt: "", endsAt: "", frequency: "once", roles: [], locationIds: [] })).toEqual({
      message: "Enter the message.",
      startsAt: "Enter the start date and time.",
      endsAt: "Enter the end date and time.",
    });
  });

  it("round-trips times through the viewer's zone", () => {
    const iso = "2027-01-06T09:30:00.000Z";
    expect(fromLocalInput(toLocalInput(iso))).toBe(iso);
    expect(fromLocalInput("nope")).toBeNull();
    expect(acknowledgedText(broadcast(1) as never)).toBe("75% (3 of 4)");
  });

  it("has no accessibility violations", async () => {
    const { view } = setup(<App />, { path: "/notifications/broadcasts", broadcasts: [broadcast(1)] });
    await screen.findByRole("row", { name: /Maintenance 1/ });
    await expectNoAxeViolations(view.container);
  });
});

describe("shared rules", () => {
  it("finds only the questions an answer can fail, in subsections too", () => {
    const content = { pages: [{ sections: [{ questions: VERSION.content.pages[0]!.sections[0]!.questions, subsections: [{ questions: [{ id: "q2", text: "", options: [{ failed: true }] }] }] }] }] };
    expect(failableQuestions(content)).toEqual([
      { id: VERSION.content.pages[0]!.sections[0]!.questions[0]!.id, text: "Is the fire door shut?" },
      { id: "q2", text: "Untitled question" },
    ]);
    expect(failableQuestions(null)).toEqual([]);
  });

  it("reads addresses once each, lowercased, and checks recipients", () => {
    expect(emailList("A@x.test; a@x.test\nb@y.test")).toEqual(["a@x.test", "b@y.test"]);
    expect(recipientProblem({ users: [], roles: [], hierarchyLevel: "", emails: "" }, true)).toBe("Choose at least one recipient.");
    expect(recipientProblem({ users: [], roles: [], hierarchyLevel: "", emails: "a@x.test" }, false)).toBe("Choose at least one recipient.");
    expect(recipientProblem({ users: [], roles: [], hierarchyLevel: "lvl", emails: "" }, false)).toBeUndefined();
  });
});
