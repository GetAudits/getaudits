import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider, type ExposedModule } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import App from "../src/App";
import { REQUIRED_FEATURES } from "../src/features";
import { fakeCopilot, type FakeOptions } from "./fakeCopilot";

export type SetupOptions = FakeOptions & {
  features?: Record<string, string[]>;
  path?: string;
  modules?: Record<string, ExposedModule>;
};

function Where() {
  const { pathname } = useLocation();
  return <output data-testid="where">{pathname}</output>;
}

/** Renders the module under `/copilot/*` with a fake host and the in-memory copilot API. */
export function setup(options: SetupOptions = {}) {
  const fake = fakeCopilot(options);
  const host = createFakeHost({
    features: options.features ?? REQUIRED_FEATURES,
    apiClient: fake.apiClient,
    modules: options.modules,
  }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter initialEntries={[options.path ?? "/copilot/"]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Routes>
            <Route path="/copilot/*" element={<App />} />
            <Route path="*" element={<p>Left the module</p>} />
          </Routes>
          <Where />
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { fake, user, view, host };
}
