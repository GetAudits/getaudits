// 024 T6: a workflow's missing location is added from the editor and chosen.
import type { AddDialogProps } from "@getaudits/ui-parts/add";
import { screen, within } from "@testing-library/react";
import { expect, it } from "vitest";
import App from "../src/App";
import { REQUIRED_FEATURES } from "../src/features";
import "../src/workflows/WorkflowEditor";
import { hex } from "./fakeWorkflows";
import { setup } from "./render";

const AddLocation = ({ onAdded }: AddDialogProps) => (
  <button type="button" onClick={() => onAdded({ id: hex(777), name: "New site", detail: { code: "NEW", companyId: hex(888), companyName: "New company" } })}>
    Save location
  </button>
);

it("adds a location to a workflow, chosen and sent", async () => {
  const { user, fake } = setup(<App />, {
    path: "/workflows/new?kind=audit",
    features: { ...REQUIRED_FEATURES, "feat:locations": ["location:portal:create"] },
    modules: { "configuration/AddLocation": { default: AddLocation } },
  });
  await user.type(await screen.findByLabelText(/^Name/), "New site audits");
  await user.click(screen.getByRole("button", { name: "Add location" }));
  await user.click(await screen.findByRole("button", { name: "Save location" }));
  const locations = screen.getByRole("group", { name: /^Locations/ });
  expect((within(locations).getByLabelText(/New site/) as HTMLInputElement).checked).toBe(true);
  await user.click(within(screen.getByRole("group", { name: /Level 1 approvers: people/ })).getByLabelText(/Ada Lovelace/));
  await user.click(screen.getByRole("button", { name: "Save workflow" }));
  expect(await screen.findByText("New site audits added")).toBeTruthy();
  expect(fake.calls.find((c) => c.method === "POST")!.body).toMatchObject({ locationIds: [hex(777)] });
});

it("offers no add buttons without the right to create", async () => {
  setup(<App />, { path: "/workflows/new?kind=audit" });
  await screen.findByLabelText(/^Name/);
  expect(screen.queryByRole("button", { name: /^Add (location|checklist|department)$/ })).toBeNull();
});
