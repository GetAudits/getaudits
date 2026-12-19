import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it } from "vitest";
import App from "../src/App";
import { REQUIRED_FEATURES } from "../src/features";
import { checklist, fakeForms } from "./fakeForms";

function renderApp(features: Record<string, string[]> = REQUIRED_FEATURES, path = "/forms") {
  const forms = fakeForms([checklist(1, { name: "Kitchen hygiene" })]);
  const host = createFakeHost({ features, apiClient: forms.apiClient }).host();
  render(
    <MemoryRouter initialEntries={[path]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Routes>
            <Route path="/forms/*" element={<App />} />
          </Routes>
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
}

describe("forms remote", () => {
  it("opens on the template builder library", async () => {
    renderApp();
    expect(await screen.findByRole("heading", { name: "Template builder" })).toBeTruthy();
    const nav = screen.getByRole("navigation", { name: "Forms" });
    expect(nav.textContent).toContain("Checklists");
  });

  it("moves between the library and the Checklists screen", async () => {
    renderApp();
    await userEvent.setup().click(await screen.findByRole("link", { name: "Checklists" }));
    expect(await screen.findByRole("heading", { name: "Checklists" })).toBeTruthy();
  });

  it("opens a checklist in the builder from the library and goes back", async () => {
    renderApp();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Actions for Kitchen hygiene" }));
    await user.click(screen.getByRole("menuitem", { name: "Edit" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Kitchen hygiene" })).toBeTruthy();
    expect(await screen.findByRole("complementary", { name: "Outline" })).toBeTruthy();
    await user.click(screen.getByRole("link", { name: "Back to the template builder" }));
    expect(await screen.findByRole("heading", { name: "Template builder" })).toBeTruthy();
  });

  it("says when the user has no checklist access", () => {
    renderApp({});
    expect(screen.getByText("No access to checklists")).toBeTruthy();
  });

  it("uses relative routes under the host path", async () => {
    renderApp(REQUIRED_FEATURES, "/forms/unknown");
    expect(await screen.findByText("Page not found")).toBeTruthy();
  });
});
