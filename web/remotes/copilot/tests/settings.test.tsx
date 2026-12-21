import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AI_SETTINGS } from "../src/features";
import { expectNoAxeViolations } from "./a11y";
import { setup } from "./render";

const VIEW_ONLY = { "feat:ai_settings": [AI_SETTINGS.view] };

describe("AI settings", () => {
  it("shows the switch off, this month's usage and the notice, with no axe violations", async () => {
    const { view } = setup({ path: "/copilot/settings" });
    expect(await screen.findByRole("heading", { name: "AI settings" })).toBeTruthy();
    expect(screen.getByText("Off")).toBeTruthy();
    expect(screen.getByText("1,200 tokens")).toBeTruthy();
    expect(screen.getByText("998,800 tokens")).toBeTruthy();
    expect(screen.getByText("Provider: Amazon Bedrock. Processing region: Asia Pacific (Mumbai).")).toBeTruthy();
    await expectNoAxeViolations(view.container);
  });

  it("turns AI on only after the notice is accepted", async () => {
    const { user, fake } = setup({ path: "/copilot/settings" });
    await user.click(await screen.findByRole("button", { name: "Turn on AI features" }));
    const dialog = await screen.findByRole("dialog", { name: "Turn on AI features" });
    expect(within(dialog).getByText("Nothing is used to train models.")).toBeTruthy();
    const turnOn = within(dialog).getByRole("button", { name: "Turn on" });
    expect((turnOn as HTMLButtonElement).disabled).toBe(true);
    await user.click(within(dialog).getByLabelText("I have read the notice and accept it for our organisation"));
    await user.click(turnOn);
    expect(await screen.findByText("On")).toBeTruthy();
    expect(fake.calls.find((c) => c.method === "PUT")?.body).toEqual({ enabled: true, noticeVersion: "1" });
    expect((screen.getByRole("link", { name: "Open Copilot" })).getAttribute("href")).toBe("/copilot/");
    expect(await screen.findByText("AI features are on")).toBeTruthy();
  });

  it("turns AI off after confirming", async () => {
    const { user, fake } = setup({ path: "/copilot/settings", settings: { enabled: true, acceptedVersion: "1", acceptedAt: "2027-01-02T10:00:00Z" } });
    await user.click(await screen.findByRole("button", { name: "Turn off AI features" }));
    const dialog = await screen.findByRole("dialog", { name: "Turn off AI features?" });
    await user.click(within(dialog).getByRole("button", { name: "Turn off" }));
    expect(await screen.findByText("Off")).toBeTruthy();
    expect(fake.calls.find((c) => c.method === "PUT")?.body).toEqual({ enabled: false, noticeVersion: null });
  });

  it("says when a changed notice turned AI off", async () => {
    setup({ path: "/copilot/settings", settings: { enabled: false, acceptedVersion: "0", noticeVersion: "1" } });
    expect(await screen.findByText(/The notice has changed/)).toBeTruthy();
  });

  it("lets a view-only person read but not change the switch", async () => {
    setup({ path: "/copilot/settings", features: VIEW_ONLY });
    expect(await screen.findByText("Only administrators with AI settings access can change this.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Turn on AI features" })).toBeNull();
  });
});
