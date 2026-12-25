// 027: the staff pages (FR-027-05 to 12).
import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { minutes, reason } from "../src/staff/OverviewPage";
import { advice } from "../src/staff/PeoplePage";
import { timeline } from "../src/staff/RequestPage";
import { expectNoAxeViolations } from "./a11y";
import { customer, hex, ME, person, problem, request } from "./fakePlatform";
import { setup } from "./render";

const ONE = `/support/customers/${customer.id}`;
const ASKED = `/support/inbox/${customer.id}/${request.id}`;
const SUPPORT = { "feat:staff": ["staff:portal:view", "staff:help:edit"] };
const heading = (name: string | RegExp) => screen.findByRole("heading", { level: 1, name });

describe("staff pages", () => {
  it.each(["overview", "customers", "inbox", "people", "announcements", "team", "log"])("%s looks like a page that does not exist to a customer", async (path) => {
    const { fake } = setup(`/support/${path}`, { features: {} });
    expect(await screen.findByText("Page not found")).toBeTruthy();
    expect(fake.calls).toEqual([]);
  });

  it.each([
    ["overview", "Overview"],
    ["customers", "Customers"],
    [`customers/${customer.id}`, "Northgate Foods"],
    ["inbox", "Inbox"],
    [`inbox/${customer.id}/${request.id}`, request.title],
    ["announcements", "Announcements"],
    ["team", "Team"],
    ["log", "Staff log"],
  ])("%s has no accessibility faults", async (path, title) => {
    const { view } = setup(`/support/${path}`);
    await heading(title);
    await waitFor(() => expect(screen.queryByText(/^Loading/)).toBeNull());
    await expectNoAxeViolations(view.container);
  });

  it("overview says why each organisation is on the list", async () => {
    setup("/support/overview");
    const row = (await screen.findByRole("link", { name: "Northgate Foods" })).closest("li")!;
    expect(row.textContent).toContain("A payment failed. The plan runs to 14 Mar 2027.");
    expect(reason({ ...customer, trial: true, lastActiveAt: null })).toBe("The trial ends on 14 Mar 2027. Nobody has used it yet.");
    expect([null, 45, 70, 6000].map(minutes)).toEqual(["None yet", "45 min", "1 h", "4 days"]);
  });

  it("customers are filtered and searched by the service", async () => {
    const { fake, user } = setup("/support/customers");
    await user.click(await screen.findByRole("button", { name: "On trial" }));
    await user.type(screen.getByRole("searchbox"), "saff{Enter}");
    await waitFor(() => expect(Object.fromEntries(fake.calls.at(-1)!.query)).toEqual({ group: "trial", search: "saff", page: "1", size: "25" }));
  });

  it("sets a plan with a reason, and shows a refusal beside its field", async () => {
    const refuse = { [`PUT /api/platform/staff/customers/${customer.id}/plan`]: () => problem(422, "invalid_date", "Choose a date after today", { field: "expiresOn" }) };
    const { fake, user } = setup(ONE, { answers: refuse });
    await user.click(await screen.findByRole("button", { name: "Set plan" }));
    const dialog = screen.getByRole("dialog");
    expect((within(dialog).getByLabelText("Plan") as HTMLSelectElement).value).toBe("business");
    await user.click(within(dialog).getByRole("button", { name: "Set plan" }));
    expect(within(dialog).getByText("Say why.")).toBeTruthy();
    expect(fake.sent("PUT")).toEqual([]);
    await user.type(within(dialog).getByLabelText(/Why/), "Invoice 114");
    await user.click(within(dialog).getByRole("button", { name: "Set plan" }));
    expect(await within(dialog).findByText("Choose a date after today")).toBeTruthy();
    expect(fake.sent("PUT")[0]![1]).toMatchObject({ plan: "business", cycle: "yearly", fullLicences: 10, reason: "Invoice 114" });
  });

  it("adds trial days only for a trial, and support cannot change a plan", async () => {
    const { fake, user, view } = setup(`/support/customers/${hex(3)}`);
    await user.click(await screen.findByRole("button", { name: "Add trial days" }));
    await user.selectOptions(screen.getByLabelText("How many"), "14");
    await user.type(screen.getByLabelText(/Why/), "Asked by phone");
    await user.click(screen.getByRole("button", { name: "Add days" }));
    await waitFor(() => expect(fake.sent("POST")).toEqual([[`/staff/customers/${hex(3)}/trial-days`, { days: 14, reason: "Asked by phone" }]]));
    view.unmount();
    setup(ONE, { features: SUPPORT });
    await heading("Northgate Foods");
    expect(screen.queryByRole("button", { name: "Set plan" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Add trial days" })).toBeNull();
  });

  it("the inbox counts what nobody has answered", async () => {
    const { fake, user } = setup("/support/inbox");
    const row = await screen.findByRole("row", { name: /Add a second company/ });
    expect(within(row).getByText("No answer yet")).toBeTruthy();
    expect(within(row).getByText("Urgent")).toBeTruthy();
    await user.click(await screen.findByRole("button", { name: "No answer yet (1)" }));
    await waitFor(() => expect(fake.calls.at(-1)!.query.get("group")).toBe("unanswered"));
  });

  it("answers a customer, and keeps a staff note apart", async () => {
    const { fake, user } = setup(ASKED, { features: SUPPORT });
    await user.type(await screen.findByLabelText("Your answer"), "Open Setup.");
    await user.click(screen.getByRole("button", { name: "Note for staff" }));
    expect(screen.queryByRole("button", { name: "Send answer" })).toBeNull();
    await user.type(screen.getByLabelText("Your note"), "Called them.");
    await user.click(screen.getByRole("button", { name: "Add note" }));
    await user.click(screen.getByRole("button", { name: "Answer" }));
    await user.click(screen.getByRole("button", { name: "Send answer" }));
    const base = `/staff/customers/${customer.id}`;
    await waitFor(() =>
      expect(fake.sent("POST")).toEqual([
        [`${base}/notes`, { body: "Called them.", requestId: request.id }],
        [`${base}/requests/${request.id}/messages`, { body: "Open Setup." }],
      ]),
    );
    expect(timeline(request).map((m) => [m.author, m.internal === true])).toEqual([
      ["Hannah Price", false],
      ["Ada Lindholm", true],
      ["Leo", false],
    ]);
  });

  it("takes, hands over and closes a request", async () => {
    const { fake, user } = setup(ASKED);
    await user.click(await screen.findByRole("button", { name: "Take it" }));
    await waitFor(() => expect(fake.sent("PATCH")).toHaveLength(1));
    await waitFor(() => expect((screen.getByLabelText("With") as HTMLSelectElement).disabled).toBe(false));
    await user.selectOptions(screen.getByLabelText("With"), hex(6));
    await waitFor(() => expect(screen.getByRole("button", { name: "Close" })).toHaveProperty("disabled", false));
    await user.click(screen.getByRole("button", { name: "Close" }));
    await waitFor(() => expect(fake.sent("PATCH").map(([, body]) => body)).toEqual([{ assigneeId: ME }, { assigneeId: hex(6) }, { status: "closed" }]));
  });

  it("finds one person by the whole address and says what keeps them out", async () => {
    const { fake, user, view } = setup("/support/people");
    const box = await screen.findByLabelText("Email address");
    await user.type(box, "ines");
    await user.click(screen.getByRole("button", { name: "Find" }));
    expect(fake.calls).toEqual([]);
    await user.type(box, "@example.com{Enter}");
    expect(await screen.findByRole("heading", { name: "Ines Matos" })).toBeTruthy();
    expect(screen.getByText(/have not used their invite/)).toBeTruthy();
    await expectNoAxeViolations(view.container);
    await user.click(screen.getByRole("button", { name: "Send the invite again" }));
    await waitFor(() => expect(fake.sent("POST")).toEqual([[`/staff/customers/${customer.id}/people/${person.id}/invite`, {}]]));
    expect(advice({ ...person, state: "active", licenceExpired: true })).toContain("licence has ended");
    expect(advice({ ...person, state: "active", roleNames: [] })).toContain("no role");
    expect(advice({ ...person, state: "active" })).toContain("Nothing here stops them");
  });

  it("writes an announcement and ends one early", async () => {
    const { fake, user } = setup("/support/announcements");
    await user.click(await screen.findByRole("button", { name: "End now: Short pause on 3 January" }));
    await waitFor(() => expect(fake.sent("PUT")[0]![1]).toMatchObject({ title: "Short pause on 3 January", audience: "everyone" }));
    await user.click(screen.getByRole("button", { name: "New announcement" }));
    await user.type(screen.getByLabelText(/Title/), "Add in place");
    await user.selectOptions(screen.getByLabelText("Who sees it"), "owners");
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(fake.sent("POST")).toHaveLength(1));
    const body = fake.sent("POST")[0]![1] as { startsAt: string; endsAt: string };
    expect(body).toMatchObject({ kind: "new", title: "Add in place", body: "", audience: "owners" });
    expect(Date.parse(body.endsAt) - Date.parse(body.startsAt)).toBe(7 * 86_400_000);
  });

  it("changes a colleague's role and access, never one's own", async () => {
    const { fake, user } = setup("/support/team");
    const mine = await screen.findByRole("row", { name: /Noor Haddad/ });
    expect(within(mine).queryByRole("button")).toBeNull();
    const row = screen.getByRole("row", { name: /Leo Martins/ });
    await user.click(within(row).getByRole("button", { name: /Actions for Leo Martins/ }));
    await user.click(await screen.findByRole("button", { name: "Remove access" }));
    await user.click(within(screen.getByRole("dialog", { name: "Remove access?" })).getByRole("button", { name: "Remove access" }));
    await waitFor(() => expect(fake.sent("PATCH")).toEqual([[`/staff/team/${hex(6)}`, { active: false }]]));
  });
});
