import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { MemoryRouter, Route, Routes, useParams } from "react-router";
import { describe, expect, it } from "vitest";
import { ChecklistsPage } from "../src/checklists/ChecklistsPage";
import { REQUIRED_FEATURES } from "../src/features";
import { checklist, DEPT_KITCHEN, DEPT_POOL, fakeForms, TAG_DAILY } from "./fakeForms";

function BuilderStub() {
  return <p>Builder for {useParams().id}</p>;
}

function setup(features: Record<string, string[]> = REQUIRED_FEATURES) {
  const forms = fakeForms([
    checklist(1, { name: "Kitchen hygiene", departmentIds: [DEPT_KITCHEN], tagIds: [TAG_DAILY], description: "Daily" }),
    checklist(2, { name: "Pool safety", status: "published", publishedVersion: 1 }),
  ]);
  const host = createFakeHost({ features, apiClient: forms.apiClient }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter initialEntries={["/forms/checklists"]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Routes>
            <Route path="/forms/checklists" element={<ChecklistsPage builderPath={(id) => `/forms/builder/${id}`} />} />
            <Route path="/forms/builder/:id" element={<BuilderStub />} />
          </Routes>
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { forms, user, view };
}

describe("Checklists screen", () => {
  it("lists checklists with their tags and departments by name", async () => {
    setup();
    const table = await screen.findByRole("table", { name: "Checklists" });
    const row = await within(table).findByRole("row", { name: /Kitchen hygiene/ });
    await waitFor(() => expect(within(row).getByText("Kitchen")).toBeTruthy());
    expect(within(row).getByText("Frequency: Daily")).toBeTruthy();
    expect(within(table).getByRole("row", { name: /Pool safety/ })).toBeTruthy();
  });

  it("edits the details, keeping tags and changing departments", async () => {
    const { user, forms } = setup();
    await screen.findByRole("table", { name: "Checklists" });
    await waitFor(() => expect(screen.getByText("Frequency: Daily")).toBeTruthy());
    await user.click(await screen.findByRole("button", { name: "Actions for Kitchen hygiene" }));
    await user.click(screen.getByRole("button", { name: "Edit details of Kitchen hygiene" }));
    const dialog = screen.getByRole("dialog", { name: "Edit details" });
    const name = within(dialog).getByRole("textbox", { name: /Name/ });
    await user.clear(name);
    await user.type(name, "Kitchen hygiene daily");
    await user.click(within(dialog).getByRole("button", { name: "Remove Kitchen" }));
    await user.type(within(dialog).getByRole("combobox", { name: "Departments" }), "Pool{Enter}");
    await user.click(within(dialog).getByRole("button", { name: "Save changes" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Edit details" })).toBeNull());
    const put = forms.calls.find((c) => c.method === "PUT")!;
    expect(put.body).toEqual({
      name: "Kitchen hygiene daily",
      description: "Daily",
      tagIds: [TAG_DAILY],
      departmentIds: [DEPT_POOL],
    });
    expect(await screen.findByText("Details saved")).toBeTruthy();
  });

  it("creates a checklist and opens the builder", async () => {
    const { user } = setup();
    await user.click(await screen.findByRole("button", { name: "New checklist" }));
    const dialog = screen.getByRole("dialog", { name: "New checklist" });
    await user.type(within(dialog).getByRole("textbox", { name: /Name/ }), "Fire doors");
    await user.click(within(dialog).getByRole("button", { name: "Create and open" }));
    expect(await screen.findByText(/^Builder for [0-9a-f]{32}$/)).toBeTruthy();
  });

  it("opens a checklist in the builder", async () => {
    const { user } = setup();
    await user.click(await screen.findByRole("button", { name: "Actions for Pool safety" }));
    await user.click(await screen.findByRole("button", { name: "Open Pool safety" }));
    expect(await screen.findByText(`Builder for ${checklist(2).id}`)).toBeTruthy();
  });

  it("offers no create or edit to a read-only user", async () => {
    setup({ "feat:checklists": ["checklist:portal:view"] });
    await screen.findByRole("table", { name: "Checklists" });
    expect(screen.queryByRole("button", { name: "New checklist" })).toBeNull();
    expect(screen.queryByRole("button", { name: /^Edit details/ })).toBeNull();
    expect(screen.getByRole("button", { name: "Open Pool safety" })).toBeTruthy();
  });

  it("searches on the server", async () => {
    const { user, forms } = setup();
    await screen.findByRole("table", { name: "Checklists" });
    await user.type(screen.getByRole("searchbox", { name: "Search checklists" }), "pool{Enter}");
    await waitFor(() =>
      expect(forms.calls.filter((c) => c.path === "/api/forms/checklists").at(-1)!.query.get("search")).toBe("pool"),
    );
    await waitFor(() => expect(screen.queryByRole("row", { name: /Kitchen hygiene/ })).toBeNull());
  });

  it("has no accessibility violations", async () => {
    const { view } = setup();
    await screen.findByRole("table", { name: "Checklists" });
    expect(await axe(view.container)).toHaveNoViolations();
  });
});
