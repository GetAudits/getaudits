import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router";
import { REQUIRED_FEATURES } from "../src/features";
import { fakeWorkflows, type FakeOptions } from "./fakeWorkflows";

export type SetupOptions = FakeOptions & { features?: Record<string, string[]>; path?: string; modules?: Record<string, { default: unknown }> };

/** Renders `element` under `/workflows/*` with a fake host and the in-memory API. */
export function setup(element: ReactNode, options: SetupOptions = {}) {
  const fake = fakeWorkflows(options);
  const host = createFakeHost({ features: options.features ?? REQUIRED_FEATURES, apiClient: fake.apiClient, modules: options.modules }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter initialEntries={[options.path ?? "/workflows/"]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Routes>
            <Route path="/workflows/*" element={element} />
            <Route path="*" element={<p>Left the module</p>} />
          </Routes>
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { fake, user, view, host };
}
