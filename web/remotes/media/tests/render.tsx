import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router";
import { REQUIRED_FEATURES } from "../src/features";
import { fakeMedia, type FakeOptions } from "./fakeMedia";

export type SetupOptions = FakeOptions & { features?: Record<string, string[]>; path?: string };

/** Renders `element` under `/media/*` with a fake host and the in-memory API. */
export function setup(element: ReactNode, options: SetupOptions = {}) {
  const fake = fakeMedia(options);
  const host = createFakeHost({ features: options.features ?? REQUIRED_FEATURES, apiClient: fake.apiClient }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter initialEntries={[options.path ?? "/media/"]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Routes>
            <Route path="/media/*" element={element} />
            <Route path="*" element={<p>Left the module</p>} />
          </Routes>
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { fake, user, view, host };
}
