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
import { fakeSettings } from "./fakeSettings";
import { CO_A, fakeActions, hex } from "./fakeActions";

const NEW = hex(777);

function setup(path: string) {
  const fake = fakeActions([]);
  let added = false;
  const apiClient: ApiClient = {
    async fetch(url, init) {
      const res = await fake.apiClient.fetch(url, init);
      if (!added || !url.includes("action-picks")) return res;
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
            <Route path="/actions/*" element={<App />} />
          </Routes>
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return userEvent.setup();
}

it("adds a location while raising an action and chooses it", async () => {
  const user = setup("/actions/");
  await user.click(await screen.findByRole("button", { name: "Create action" }, { timeout: 5000 }));
  const dialog = await screen.findByRole("dialog", { name: "Create action" });
  await user.type(await within(dialog).findByLabelText(/Title/), "Broken gate");
  await user.click(within(dialog).getByRole("button", { name: "Add location" }));
  await user.click(await screen.findByRole("button", { name: "Save location" }));
  await waitFor(() => expect((within(dialog).getByRole("combobox", { name: /Location/ }) as HTMLSelectElement).selectedOptions[0]!.text).toBe("New site"));
  expect((within(dialog).getByLabelText(/Title/) as HTMLInputElement).value).toBe("Broken gate");
});

it("adds a location to an assignee rule and chooses it", async () => {
  const fake = fakeSettings({});
  const AddLocation = ({ onAdded }: AddDialogProps) => (
    <button type="button" onClick={() => onAdded({ id: NEW, name: "New site", detail: { code: "N1", companyName: "Company A" } })}>
      Save location
    </button>
  );
  const host = createFakeHost({
    features: { ...REQUIRED_FEATURES, "feat:locations": ["location:portal:create"] },
    apiClient: fake.apiClient,
    modules: { "configuration/AddLocation": { default: AddLocation } },
  }).host();
  render(
    <MemoryRouter initialEntries={["/actions/assignees"]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Routes>
            <Route path="/actions/*" element={<App />} />
          </Routes>
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  const user = userEvent.setup();
  await user.click(await screen.findByRole("button", { name: "Add rule" }, { timeout: 5000 }));
  const dialog = await screen.findByRole("dialog", { name: "Add assignee rule" });
  await user.click(within(dialog).getByRole("button", { name: "Add location" }));
  await user.click(await screen.findByRole("button", { name: "Save location" }));
  expect((within(dialog).getByRole("checkbox", { name: /New site \(N1\)/ }) as HTMLInputElement).checked).toBe(true);
});
