// 024 T3 (AC-024-04): a missing location is added from the form, which keeps what was typed.
import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider, type ApiClient } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import type { AddDialogProps } from "@getaudits/ui-parts/add";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { expect, it } from "vitest";
import App from "../src/App";
import { REQUIRED_FEATURES } from "../src/features";
import { CO_A, fakeSchedules, hex } from "./fakeSchedules";

const NEW = hex(777);

function setup(path: string) {
  const fake = fakeSchedules([]);
  let added = false;
  const apiClient: ApiClient = {
    async fetch(url, init) {
      const res = await fake.apiClient.fetch(url, init);
      if (!added || !url.includes("schedule-picks")) return res;
      const body = (await res.json()) as { locations: unknown[] };
      const site = { id: NEW, name: "New site", code: "", timeZone: "Asia/Kolkata", companyId: CO_A, tags: [] };
      return new Response(JSON.stringify({ ...body, locations: [...body.locations, site] }), { status: 200, headers: { "Content-Type": "application/json" } });
    },
  };
  const AddLocation = ({ onAdded }: AddDialogProps) => (
    <button
      type="button"
      onClick={() => {
        added = true;
        onAdded({ id: NEW, name: "New site" });
      }}
    >
      Save location
    </button>
  );
  const host = createFakeHost({
    features: { ...REQUIRED_FEATURES, "feat:locations": ["location:portal:create"] },
    apiClient,
    companies: [{ id: CO_A, name: "Company A", code: "A" }],
    modules: { "configuration/AddLocation": { default: AddLocation } },
  }).host();
  render(
    <MemoryRouter initialEntries={[path]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Routes>
            <Route path="/schedules/*" element={<App />} />
          </Routes>
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return userEvent.setup();
}

it("adds a location from a half filled schedule and ticks it", async () => {
  const user = setup("/schedules/new");
  await user.type(await screen.findByRole("textbox", { name: /Category/ }, { timeout: 5000 }), "Safety");
  await user.click(screen.getByRole("button", { name: "Add location" }));
  await user.click(await screen.findByRole("button", { name: "Save location" }));
  const locations = screen.getByRole("group", { name: "Locations" });
  await waitFor(() => expect((within(locations).getByRole("checkbox", { name: "New site" }) as HTMLInputElement).checked).toBe(true));
  expect((screen.getByRole("textbox", { name: /Category/ }) as HTMLInputElement).value).toBe("Safety");
  // No right to make checklists here, so there is no button for one.
  expect(screen.queryByRole("button", { name: "Add checklist" })).toBeNull();
});
