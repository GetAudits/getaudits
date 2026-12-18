import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, describe, expect, it } from "vitest";
import App from "../src/App";
import { REQUIRED_FEATURES } from "../src/features";

afterEach(() => cleanup());

function renderApp(features: Record<string, string[]>, path = "/template") {
  const fake = createFakeHost({ features });
  render(
    <MemoryRouter initialEntries={[path]}>
      <HostProvider value={fake.host()}>
        <Routes>
          <Route path="/template/*" element={<App />} />
        </Routes>
      </HostProvider>
    </MemoryRouter>,
  );
}

describe("template remote", () => {
  it("shows the company and session from the host", () => {
    renderApp(REQUIRED_FEATURES);
    expect(screen.getByRole("heading", { name: "Template module" })).toBeTruthy();
    expect(screen.getByText(/Dev Company North \(DEV-N\), signed in as Dev User/)).toBeTruthy();
  });

  it("shows the add button only with the edit action", () => {
    renderApp(REQUIRED_FEATURES);
    expect(screen.getByRole("button", { name: "Add item" })).toBeTruthy();
    cleanup();
    renderApp({ "feat:template": ["template:portal:view"] });
    expect(screen.queryByRole("button", { name: "Add item" })).toBeNull();
  });

  it("uses relative routes under the host path", () => {
    renderApp(REQUIRED_FEATURES, "/template/unknown");
    expect(screen.getByText("Page not found")).toBeTruthy();
  });
});
