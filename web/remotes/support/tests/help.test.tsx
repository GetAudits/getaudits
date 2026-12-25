// 027: Help for a customer's people (FR-027-01, 02).
import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { expectNoAxeViolations } from "./a11y";
import { asked, problem } from "./fakePlatform";
import { setup } from "./render";

const HELP = "/api/platform/help/requests";

describe("Help", () => {
  it("lists what the person asked, with the state in their words", async () => {
    const { view } = setup("/support/", { features: {} });
    const row = await screen.findByRole("row", { name: /Add a second company/ });
    expect(within(row).getByText("Answered")).toBeTruthy();
    expect(within(row).getByRole("link", { name: "Add a second company" }).getAttribute("href")).toBe(`/support/requests/${asked.id}`);
    expect(screen.queryByRole("columnheader", { name: "Asked by" })).toBeNull();
    await expectNoAxeViolations(view.container);
  });

  it("shows the Owner who asked", async () => {
    setup("/support/", { features: {}, owner: true });
    expect(await screen.findByRole("columnheader", { name: "Asked by" })).toBeTruthy();
  });

  it("sends a question with the page the person came from, then opens it", async () => {
    const { fake, user } = setup("/support?from=/audits/start", { features: {} });
    await user.click(await screen.findByRole("button", { name: "Ask support" }));
    const dialog = screen.getByRole("dialog", { name: "Ask support" });
    await user.click(within(dialog).getByRole("button", { name: "Send" }));
    expect(within(dialog).getByText("Say what you need in a few words.")).toBeTruthy();
    expect(fake.sent("POST")).toEqual([]);
    await user.selectOptions(within(dialog).getByLabelText("What is it about?"), "fault");
    await user.type(within(dialog).getByLabelText(/In a few words/), "Report never arrives");
    await user.type(within(dialog).getByLabelText(/Tell us more/), "It says sent.");
    await user.click(within(dialog).getByRole("button", { name: "Send" }));
    expect(await screen.findByRole("heading", { level: 1, name: asked.title })).toBeTruthy();
    expect(fake.sent("POST")).toEqual([["/help/requests", { kind: "fault", title: "Report never arrives", body: "It says sent.", page: "/audits/start" }]]);
  });

  it("keeps the question when it could not be sent", async () => {
    const { user } = setup("/support/", { features: {}, answers: { [`POST ${HELP}`]: () => problem(429, "too_many_requests", "You have asked 20 questions today.") } });
    await user.click(await screen.findByRole("button", { name: "Ask support" }));
    await user.type(screen.getByLabelText(/In a few words/), "One more");
    await user.type(screen.getByLabelText(/Tell us more/), "Please.");
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect((await screen.findByRole("alert")).textContent).toContain("You have asked 20 questions today.");
    expect((screen.getByLabelText(/In a few words/) as HTMLInputElement).value).toBe("One more");
  });

  it("shows the conversation, takes a reply and closes it", async () => {
    const { fake, user, view } = setup(`/support/requests/${asked.id}`, { features: {} });
    const messages = await screen.findByRole("list", { name: "Messages" });
    expect(within(messages).getByText(/from GetAudits/).textContent).toContain("Leo");
    await expectNoAxeViolations(view.container);
    await user.type(screen.getByLabelText("Reply"), "Thank you");
    await user.click(screen.getByRole("button", { name: "Send" }));
    await user.click(await screen.findByRole("button", { name: "This is solved" }));
    expect(fake.sent("POST")).toEqual([
      [`/help/requests/${asked.id}/messages`, { body: "Thank you" }],
      [`/help/requests/${asked.id}/close`, {}],
    ]);
  });
});
