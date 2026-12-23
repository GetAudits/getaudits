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
  it("opens users when only users are allowed", async () => {
    renderApp({ "feat:users": ["user:portal:view"] });
    expect(await screen.findByRole("heading", { name: "Users" })).toBeTruthy();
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

  // AC-017-04: the side menu lists the pages (017); the screen draws no page bar of its own.
  it("draws no page bar, whatever screen is open", async () => {
    renderApp(REQUIRED_FEATURES, "/configuration/permissions");
    expect(await screen.findByRole("heading", { name: "Permission sets" })).toBeTruthy();
    expect(screen.queryByRole("navigation", { name: "Configuration" })).toBeNull();
  });
});
