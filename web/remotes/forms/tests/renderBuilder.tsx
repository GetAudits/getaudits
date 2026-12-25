import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { BuilderPage } from "../src/builder/BuilderPage";
import { REQUIRED_FEATURES } from "../src/features";
import type { ChecklistOut, DraftOut } from "../src/api/generated/forms/types.gen";
import { checklist, draftOf, fakeForms, hex } from "./fakeForms";

export const BUILDER_ID = hex(1);

/** The builder for checklist 1 (published, one Single choice question) on the fake services. */
export const FULL = { "feat:checklists": ["checklist:portal:view", "checklist:portal:create", "checklist:portal:edit", "checklist:portal:archive"] };

type Options = {
  row?: Partial<ChecklistOut>;
  /** Change the draft's content before the builder loads it. */
  draft?: (d: DraftOut) => void;
  /** Autosave delay in milliseconds; long values leave saving to explicit steps. */
  autosaveDelay?: number;
};

export function renderBuilder(features: Record<string, string[]> = REQUIRED_FEATURES, options: Options = {}) {
  const row = checklist(1, { name: "Kitchen hygiene", status: "published", publishedVersion: 1, inUse: true, ...options.row });
  const forms = fakeForms([row]);
  const draft = draftOf(row);
  options.draft?.(draft);
  forms.drafts.set(BUILDER_ID, draft);
  if (row.publishedVersion) {
    forms.versions.set(BUILDER_ID, [
      { id: hex(9001), number: 1, publishedAt: "2026-12-01T09:00:00Z", publishedByName: "Ana Admin", questionCount: 1, sectionCount: 1, maxScore: 1, content: draftOf(row).content },
    ]);
  }
  const host = createFakeHost({ features, apiClient: forms.apiClient }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter initialEntries={[`/forms/builder/${BUILDER_ID}`]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Routes>
            <Route path="/forms/builder/:id" element={<BuilderPage libraryPath="/forms/" usesPath={(id) => `/forms/used/${id}`} autosaveDelay={options.autosaveDelay ?? 30} />} />
          </Routes>
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  const saves = () => forms.calls.filter((c) => c.method === "PUT" && c.path.endsWith("/draft"));
  const lastContent = () => saves().at(-1)?.body.content as { pages: { sections: { questions: Record<string, unknown>[] }[] }[] };
  return { forms, user, view, saves, lastContent };
}
