import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, describe, expect, it } from "vitest";
import App from "../src/App";
import { REQUIRED_FEATURES } from "../src/features";
import { createFakePlatform } from "./fakePlatform";

afterEach(() => cleanup());

function renderApp(features: Record<string, string[]>, path = "/configuration") {
  render(
    <MemoryRouter initialEntries={[path]}>
      <HostProvider value={createFakeHost({ features, apiClient: createFakePlatform([]).apiClient }).host()}>
        <ToastProvider>
          <Routes>
            <Route path="/configuration/*" element={<App />} />
          </Routes>
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
}

describe("configuration remote shell", () => {
  it("opens users when only users are allowed, with links only to allowed screens", async () => {
    renderApp({ "feat:users": ["user:portal:view"] });
    expect(await screen.findByRole("heading", { name: "Users" })).toBeTruthy();
    const nav = screen.getByRole("navigation", { name: "Configuration" });
    expect(nav.textContent).toContain("Users");
    expect(nav.textContent).not.toContain("Companies");
  });

  // Screens load lazily (plan A10 of feature 002), so the headings arrive after a moment.
  it("opens companies when the user may view them", async () => {
    renderApp(REQUIRED_FEATURES);
    expect(await screen.findByRole("heading", { name: "Companies" })).toBeTruthy();
  });

  it("opens locations when only locations are allowed", async () => {
    renderApp({ "feat:locations": ["location:portal:view"] });
    expect(await screen.findByRole("heading", { name: "Locations" })).toBeTruthy();
  });

  it("says so when nothing is allowed", () => {
    renderApp({});
    expect(screen.getByText("Nothing to configure")).toBeTruthy();
  });

  it("unknown paths inside the module show not found", () => {
    renderApp(REQUIRED_FEATURES, "/configuration/nope");
    expect(screen.getByText("Page not found")).toBeTruthy();
    expect(screen.getByRole("link", { name: /Go to/ }).getAttribute("href")).toBe("/configuration/companies");
  });

  it("links to sibling screens from the module root, whatever screen is open", async () => {
    renderApp(REQUIRED_FEATURES, "/configuration/permissions");
    const nav = screen.getByRole("navigation", { name: "Configuration" });
    const hrefs = Array.from(nav.querySelectorAll("a")).map((a) => a.getAttribute("href"));
    expect(hrefs).toContain("/configuration/locations");
    expect(hrefs.every((h) => /^\/configuration\/[a-z-]+$/.test(h ?? ""))).toBe(true);
    expect(await screen.findByRole("heading", { name: "Permission sets" })).toBeTruthy();
  });
});
