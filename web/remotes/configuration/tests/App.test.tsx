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
  it("opens companies when the user may view them", () => {
    renderApp(REQUIRED_FEATURES);
    expect(screen.getByRole("heading", { name: "Companies" })).toBeTruthy();
  });

  it("opens locations when only locations are allowed", () => {
    renderApp({ "feat:locations": ["location:portal:view"] });
    expect(screen.getByRole("heading", { name: "Locations" })).toBeTruthy();
  });

  it("says so when nothing is allowed", () => {
    renderApp({});
    expect(screen.getByText("Nothing to configure")).toBeTruthy();
  });

  it("unknown paths inside the module show not found", () => {
    renderApp(REQUIRED_FEATURES, "/configuration/nope");
    expect(screen.getByText("Page not found")).toBeTruthy();
  });
});
