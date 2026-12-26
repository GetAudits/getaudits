import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { STAFF, STAFF_FEATURES, USER_FEATURES } from "../src/features";
import { expectNoAxeViolations } from "./a11y";
import { fakeJoining, ID, invitation } from "./fakeJoining";
import { setup } from "./render";

// 033 T5 and T6: sending and following invitations (FR-033-05 to 11, 17, 18). Made-up values only.
type Options = NonNullable<Parameters<typeof fakeJoining>[0]>;
type User = ReturnType<typeof setup>["user"];

function open(path: string, options: Options = {}, features = USER_FEATURES) {
  const fake = fakeJoining(options);
  return { fake, ...setup(path, { features, apiClient: fake.apiClient }) };
}
const where = () => screen.getByTestId("where").textContent;

async function menu(user: User, name: string, item: string) {
  await user.click(await screen.findByRole("button", { name: `Actions for ${name}` }));
  await user.click(await screen.findByRole("button", { name: item }));
}

describe("inviting people", () => {
  it("checks the list first, says who is left out, and sends only to the rest", async () => {
    const { fake, user, view } = open("/joining/invite", { reasons: { "tomas@example.test": "Already has an account here." } });
    await user.type(await screen.findByLabelText(/^Email addresses/), "Ines Sousa <ines@example.test>{Enter}tomas@example.test");
    await user.selectOptions(screen.getByLabelText(/^Role/), "Auditor (Lite licence)");
    expect(screen.getByText(/12 Lite licences free/)).toBeTruthy();
    await user.click(await screen.findByLabelText("Alfama"));
    const preview = within(screen.getByRole("complementary", { name: "What they will see" }));
    expect(preview.getByText("Ines Sousa")).toBeTruthy();
    expect(preview.getByText("Alfama")).toBeTruthy();
    await expectNoAxeViolations(view.container);

    await user.click(screen.getByRole("button", { name: "Check the list" }));
    expect(await screen.findByText("Already has an account here.")).toBeTruthy();
    expect(fake.sentTo("/invitations")).toHaveLength(0);

    await user.click(screen.getByRole("button", { name: "Send 1 invitation" }));
    await waitFor(() => expect(where()).toBe("/joining/invitations"));
    expect(fake.sentTo("/invitations")[0]!.body).toEqual({
      message: "Welcome!",
      people: [{ email: "ines@example.test", firstName: "Ines", lastName: "Sousa", roleId: ID(1), licenceType: "LITE", locationIds: [ID(20)] }],
    });
  });

  it("asks for an address and a role, and never offers Owner", async () => {
    const { fake, user } = open("/joining/invite");
    await user.type(await screen.findByLabelText(/^Email addresses/), "nobody");
    await user.click(screen.getByRole("button", { name: "Check the list" }));
    expect(screen.getByText("Not a full address: nobody.")).toBeTruthy();
    expect(screen.getByText("Choose a role.")).toBeTruthy();
    expect(screen.queryByRole("option", { name: /^Owner/ })).toBeNull();
    expect(fake.sentTo("/check")).toHaveLength(0);
  });

  it("says when a CSV file is too large", async () => {
    const { user } = open("/joining/invite");
    await user.upload(await screen.findByLabelText("CSV file"), new File(["x".repeat(1_000_001)], "team.csv", { type: "text/csv" }));
    expect(await screen.findByText("That file is too large. Use one under 1 MB.")).toBeTruthy();
  });

  it("reads a CSV file into the box", async () => {
    const { user } = open("/joining/invite");
    await user.upload(await screen.findByLabelText("CSV file"), new File(["email,first name\nines@example.test,Ines"], "team.csv", { type: "text/csv" }));
    await waitFor(() => expect(screen.getByLabelText<HTMLTextAreaElement>(/^Email addresses/).value).toBe("Ines <ines@example.test>"));
  });
});

describe("inviting a team after signing up", () => {
  it("sends to those filled in and goes on", async () => {
    const { fake, user } = open("/joining/team");
    const first = within(await screen.findByRole("group", { name: "Person 1" }));
    await user.type(first.getByLabelText(/^Email address/), "ravi@example.test");
    await user.click(screen.getByRole("button", { name: "Send 1 invitation" }));
    await waitFor(() => expect(where()).toBe("/forms/get-started"));
    expect(fake.sentTo("/invitations")[0]!.body).toEqual({ people: [{ email: "ravi@example.test", roleId: ID(1), licenceType: "LITE" }] });
  });

  it("keeps those who could not be invited, with the reason, and can be skipped", async () => {
    const { user, view } = open("/joining/team", { reasons: { "ravi@example.test": "No free licence." } });
    const first = within(await screen.findByRole("group", { name: "Person 1" }));
    await user.type(first.getByLabelText(/^Email address/), "ravi@example.test");
    await user.click(screen.getByRole("button", { name: "Send 1 invitation" }));
    expect(await screen.findByText("No free licence.")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Skip for now" }).getAttribute("href")).toBe("/forms/get-started");
    await expectNoAxeViolations(view.container);
  });
});

describe("the list of invitations", () => {
  const items = [invitation({ openedAt: "2026-12-27T09:00:00Z" }), invitation({ id: ID(11), email: "dana@example.test", firstName: "Dana", lastName: "Cole", state: "accepted", acceptedAt: "2026-12-26T12:00:00Z" })];

  it("shows how far each has got, filters by status and is accessible", async () => {
    const { fake, user, view } = open("/joining/invitations", { items });
    expect(await screen.findByText("Opened 27 Dec 2026")).toBeTruthy();
    expect(screen.getByText("Joined 26 Dec 2026")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Actions for Dana Cole" })).toBeNull();
    await expectNoAxeViolations(view.container);
    await user.click(screen.getByRole("tab", { name: /^Joined/ }));
    await waitFor(() => expect(screen.queryByText("Ines Sousa")).toBeNull());
    expect(fake.calls.at(-1)!.query.get("state")).toBe("accepted");
  });

  it("sends again, and says so when the email did not go", async () => {
    const { fake, user } = open("/joining/invitations", { items, sent: false });
    await menu(user, "Ines Sousa", "Send again");
    expect(await screen.findByText(/The email could not be sent/)).toBeTruthy();
    expect(fake.sentTo("/send-again")).toHaveLength(1);
  });

  it("warns before making a new link, then shows it once", async () => {
    const { fake, user } = open("/joining/invitations", { items });
    await menu(user, "Ines Sousa", "Copy a link");
    expect(fake.sentTo("/link")).toHaveLength(0);
    await user.click(await screen.findByRole("button", { name: "Make a link" }));
    expect((await screen.findByLabelText<HTMLInputElement>(/^Link/)).value).toBe("https://app.example.test/join#made-up");
  });

  it("withdraws only after asking", async () => {
    const { fake, user } = open("/joining/invitations", { items });
    await menu(user, "Ines Sousa", "Withdraw");
    const dialog = within(await screen.findByRole("dialog"));
    await user.click(dialog.getByRole("button", { name: "Withdraw" }));
    expect(await screen.findByText("Invitation withdrawn")).toBeTruthy();
    expect(fake.sentTo("/withdraw")).toHaveLength(1);
  });
});

describe("the settings", () => {
  it("saves the days, the domains and the message", async () => {
    const { fake, user, view } = open("/joining/settings");
    await user.selectOptions(await screen.findByLabelText("An invitation works for"), "14 days");
    await user.type(screen.getByLabelText("Email domains"), "@Example.test{Enter}");
    await expectNoAxeViolations(view.container);
    await user.click(screen.getByRole("button", { name: "Save settings" }));
    expect(await screen.findByText("Settings saved")).toBeTruthy();
    expect(fake.sentTo("/settings")[0]!.body).toEqual({ days: 14, remind: true, domains: ["example.test"], message: "Welcome!" });
  });
});

describe("invitations from GetAudits", () => {
  const asked = invitation({ id: ID(30), kind: "staff", email: "leo@example.test", firstName: "Leo", lastName: "Park", role: "product_owner", state: "to_confirm", sentAt: null });
  const support = { "feat:staff": [STAFF.view] };

  it("lets a product owner agree to another's new product owner", async () => {
    const { fake, user } = open("/joining/staff", { items: [asked] }, STAFF_FEATURES);
    await menu(user, "Leo Park", "Agree and send");
    await waitFor(() => expect(fake.sentTo("/confirm")).toHaveLength(1));
  });

  it("offers support the usual trial only, and no colleagues", async () => {
    const { fake, user } = open("/joining/staff", { items: [asked] }, support);
    await user.click(await screen.findByRole("button", { name: "Invite a company" }));
    expect(screen.queryByRole("button", { name: "Invite a colleague" })).toBeNull();
    const dialog = within(await screen.findByRole("dialog"));
    expect(within(dialog.getByLabelText("Free trial")).getAllByRole("option").map((o) => o.textContent)).toEqual(["14 days"]);
    await user.type(dialog.getByLabelText(/^Company name/), "Saffron Table");
    await user.type(dialog.getByLabelText(/^Owner's first name/), "Asha");
    await user.type(dialog.getByLabelText(/^Owner's last name/), "Rao");
    await user.type(dialog.getByLabelText(/^Owner's email/), "asha@example.test");
    await user.click(dialog.getByRole("button", { name: "Send the invitation" }));
    expect(await screen.findByText("Invitation sent to asha@example.test")).toBeTruthy();
    expect(fake.sentTo("/companies")[0]!.body).toEqual({ companyName: "Saffron Table", firstName: "Asha", lastName: "Rao", email: "asha@example.test", message: "", trialDays: 14 });
  });

  it("invites a colleague in a staff role", async () => {
    const { fake, user, view } = open("/joining/staff", {}, STAFF_FEATURES);
    await user.click(await screen.findByRole("button", { name: "Invite a colleague" }));
    const dialog = within(await screen.findByRole("dialog"));
    await expectNoAxeViolations(view.container);
    await user.type(dialog.getByLabelText(/^Work email/), "leo@example.test");
    await user.selectOptions(dialog.getByLabelText("Staff role"), "Support lead");
    await user.click(dialog.getByRole("button", { name: "Send the invitation" }));
    await waitFor(() => expect(fake.sentTo("/colleagues")[0]?.body).toMatchObject({ email: "leo@example.test", role: "support_lead" }));
  });

  it("shows what the server refused, even about something the form does not show", async () => {
    const refuse = { colleagues: { status: 422, code: "validation_error", message: "Two problems", details: [{ loc: ["body", "message"], message: "Leave web addresses out." }] } };
    const { user } = open("/joining/staff", { refuse }, STAFF_FEATURES);
    await user.click(await screen.findByRole("button", { name: "Invite a colleague" }));
    const dialog = within(await screen.findByRole("dialog"));
    await user.type(dialog.getByLabelText(/^Work email/), "leo@example.test");
    await user.click(dialog.getByRole("button", { name: "Send the invitation" }));
    expect(await dialog.findByText("Leave web addresses out.")).toBeTruthy();
    refuse.colleagues.details = [{ loc: ["body", "message"], message: "Too long." }, { loc: ["body", "place"], message: "Choose another place." }];
    await user.click(dialog.getByRole("button", { name: "Send the invitation" }));
    expect(await dialog.findByText("Too long.")).toBeTruthy();
    expect(dialog.getByRole("alert").textContent).toContain("Choose another place.");
  });
});

it.each(["invitations", "invite", "team", "settings", "staff"])("hides %s from someone who may not open it", async (page) => {
  const { fake } = open(`/joining/${page}`, {}, { "feat:audits": ["audit:portal:view"] });
  expect(await screen.findByRole("heading", { name: "Page not found" })).toBeTruthy();
  expect(fake.calls).toHaveLength(0);
});
