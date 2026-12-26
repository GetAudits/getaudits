import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider, type ApiClient } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import App from "../src/App";

function Where() {
  const { pathname } = useLocation();
  return <output data-testid="where">{pathname}</output>;
}

/** Renders the module under `/joining/*` with a fake host. */
export function setup(path: string, { features, apiClient }: { features: Record<string, string[]>; apiClient?: ApiClient }) {
  const host = createFakeHost({ features, ...(apiClient ? { apiClient } : {}) }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter initialEntries={[path]}>
      <HostProvider value={host}>
        <ToastProvider>
          <main>
            <Routes>
              <Route path="/joining/*" element={<App />} />
            </Routes>
          </main>
          <Where />
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { user, view };
}
