import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { BuilderPage } from "../src/builder/BuilderPage";
import { REQUIRED_FEATURES } from "../src/features";
import { checklist, draftOf, fakeForms, hex } from "./fakeForms";

export const BUILDER_ID = hex(1);

/** The builder for checklist 1 (published, one Single choice question) on the fake services. */
export function renderBuilder(features: Record<string, string[]> = REQUIRED_FEATURES) {
  const row = checklist(1, { name: "Kitchen hygiene", status: "published", publishedVersion: 1 });
  const forms = fakeForms([row]);
  forms.drafts.set(BUILDER_ID, draftOf(row));
  const host = createFakeHost({ features, apiClient: forms.apiClient }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter initialEntries={[`/forms/builder/${BUILDER_ID}`]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Routes>
            <Route path="/forms/builder/:id" element={<BuilderPage libraryPath="/forms/" autosaveDelay={30} />} />
          </Routes>
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  const saves = () => forms.calls.filter((c) => c.method === "PUT" && c.path.endsWith("/draft"));
  const lastContent = () => saves().at(-1)?.body.content as { pages: { sections: { questions: Record<string, unknown>[] }[] }[] };
  return { forms, user, view, saves, lastContent };
}
