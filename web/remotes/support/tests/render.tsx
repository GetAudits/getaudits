import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import App from "../src/App";
import { STAFF_FEATURES } from "../src/features";
import { fakePlatform, ME, type FakeOptions } from "./fakePlatform";

export type SetupOptions = FakeOptions & { features?: Record<string, string[]>; owner?: boolean };

function Where() {
  const { pathname } = useLocation();
  return <output data-testid="where">{pathname}</output>;
}

/** Renders the module under `/support/*` with a fake host and the in-memory platform routes. */
export function setup(path = "/support/", { features = STAFF_FEATURES, owner, ...options }: SetupOptions = {}) {
  const fake = fakePlatform(options);
  const base = createFakeHost({ features, apiClient: fake.apiClient }).host();
  const host = { ...base, session: { ...base.session, userId: ME, owner } };
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter initialEntries={[path]}>
      <HostProvider value={host}>
        <ToastProvider>
          <main>
            <Routes>
              <Route path="/support/*" element={<App />} />
            </Routes>
          </main>
          <Where />
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { fake, user, view };
}
