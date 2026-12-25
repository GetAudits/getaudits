import "@getaudits/ui-kit/tokens.css";
import "@getaudits/ui-kit/kit.css";
import "@getaudits/ui-kit/menu.css";
import "@getaudits/ui-kit/phone.css";
import { StrictMode, type ComponentType } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router";
import { DevHost } from "./DevHost";
import type { FakeHostOptions } from "./fakeHost";

/**
 * Entry for a remote's `dev` script: renders the remote's App in the stub host under `/*`, so the
 * remote's own relative routes work as they do under the real host's `/<remote>/*`.
 */
export function mountDevHost(
  app: ComponentType,
  options: FakeHostOptions & { name?: string } = {},
  element: HTMLElement | null = document.getElementById("root"),
): void {
  if (!element) throw new Error("mountDevHost needs an element with id root");
  createRoot(element).render(
    <StrictMode>
      <BrowserRouter>
        <Routes>
          <Route path="/*" element={<DevHost app={app} {...options} />} />
        </Routes>
      </BrowserRouter>
    </StrictMode>,
  );
}
