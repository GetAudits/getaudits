// 024 T6: a rule's missing location is added from the dialog and chosen.
import type { AddDialogProps } from "@getaudits/ui-parts/add";
import { screen, within } from "@testing-library/react";
import { expect, it } from "vitest";
import App from "../src/App";
import { REQUIRED_FEATURES } from "../src/features";
import "../src/rules/RulesPage";
import { hex } from "./fakeNotifications";
import { setup } from "./render";

const AddLocation = ({ onAdded }: AddDialogProps) => (
  <button type="button" onClick={() => onAdded({ id: hex(777), name: "New site", detail: { code: "NEW", companyId: hex(888), companyName: "New company" } })}>
    Save location
  </button>
);

it("adds a location to a distribution rule and keeps what was typed", async () => {
  const { user } = setup(<App />, {
    path: "/notifications/rules",
    features: { ...REQUIRED_FEATURES, "feat:locations": ["location:portal:create"] },
    modules: { "configuration/AddLocation": { default: AddLocation } },
  });
  await user.click(await screen.findByRole("button", { name: "Add rule" }));
  const dialog = await screen.findByRole("dialog", { name: "Add distribution rule" });
  await user.type(within(dialog).getByLabelText(/^Name/), "Reports");
  await user.click(within(dialog).getByRole("button", { name: "Add location" }));
  await user.click(await screen.findByRole("button", { name: "Save location" }));
  expect((within(dialog).getByRole("checkbox", { name: /New site/ }) as HTMLInputElement).checked).toBe(true);
  expect((within(dialog).getByLabelText(/^Name/) as HTMLInputElement).value).toBe("Reports");
});
