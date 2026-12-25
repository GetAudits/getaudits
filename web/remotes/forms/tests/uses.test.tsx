import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider, type ApiClient } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it } from "vitest";
import { REQUIRED_FEATURES } from "../src/features";
import { UsesPage } from "../src/uses/UsesPage";
import { usedBy } from "../src/uses/usesMap";
import type { Answers } from "../src/uses/usesApi";
import { expectNoAxeViolations } from "./a11y";
import { checklist, fakeForms, hex, problem } from "./fakeForms";

const none = { items: [], total: 0, hidden: 0 };
const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });

function setup(uses: Record<string, unknown>) {
  const forms = fakeForms([checklist(1, { name: "Kitchen safety", status: "published", publishedVersion: 7, questionCount: 44 })]);
  let failures = 1;
  const apiClient: ApiClient = {
    async fetch(path, init) {
      const kind = /^\/api\/(\w+)\/checklist-uses\//.exec(path)?.[1];
      if (!kind) return forms.apiClient.fetch(path, init);
      if (uses[kind] === "fails once" && failures-- > 0) return problem(500, "internal_error", "Internal server error");
      return json(uses[kind] === "fails once" ? none : (uses[kind] ?? none));
    },
  };
  const view = render(
    <MemoryRouter initialEntries={[`/forms/used/${hex(1)}`]}>
      <HostProvider value={createFakeHost({ features: REQUIRED_FEATURES, apiClient }).host()}>
        <ToastProvider>
          <Routes>
            <Route path="/forms/used/:id" element={<UsesPage libraryPath="/forms/" builderPath={(id) => `/forms/builder/${id}`} />} />
          </Routes>
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { user: userEvent.setup(), view };
}

describe("where a checklist is used (028 T4)", () => {
  it("shows what starts it and what follows, with a link to each", async () => {
    const { user, view } = setup({
      schedules: { items: [{ id: hex(7), name: "Morning check", note: "212 locations" }, { id: hex(8), name: "Monthly round", note: "14 locations" }], total: 2, hidden: 0 },
      workflows: { items: [{ id: hex(9), name: "Low scores", note: "Audits, 1 level" }], total: 1, hidden: 0 },
    });
    await user.click(await screen.findByRole("button", { name: /^Morning check/ }));
    expect(screen.getByRole("link", { name: "Open the schedule" }).getAttribute("href")).toBe(`/schedules/${hex(7)}`);
    await user.click(screen.getByRole("button", { name: /^Low scores/ }));
    expect(screen.getByRole("link", { name: "Open the approval workflow" }).getAttribute("href")).toBe(`/workflows/${hex(9)}/edit`);
    await user.click(screen.getByRole("button", { name: /^No report email/ }));
    expect(screen.getByRole("link", { name: "Add a report email" })).toBeTruthy();
    await expectNoAxeViolations(view.container);
  });

  it("says how many are hidden and never which (AC-028-03)", async () => {
    const { user } = setup({ schedules: { items: [], total: 0, hidden: 3 } });
    await user.click(await screen.findByRole("button", { name: /^3 schedules you cannot see/ }));
    expect(screen.getByText(/outside your access/)).toBeTruthy();
  });

  it("keeps the others when one service fails, and tries again", async () => {
    const { user } = setup({ notifications: "fails once", audits: { items: [{ id: hex(5), name: "Harbour round", note: "3 checklists together" }], total: 1, hidden: 0 } });
    await user.click(await screen.findByRole("button", { name: /^Could not load report emails/ }));
    expect(screen.getByRole("button", { name: /^Harbour round/ })).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("button", { name: /^No report email/ })).toBeTruthy();
  });

  it("puts the uses in one sentence for the builder", () => {
    const ready = (total: number, hidden = 0) => ({ state: "ready" as const, items: [], total, hidden });
    const answers: Answers = { schedules: ready(2), audits: ready(0), workflows: ready(1), notifications: ready(0, 1), actions: { state: "failed", message: "x" } };
    expect(usedBy(answers)).toBe("2 schedules, 1 approval workflow and 1 report email");
    expect(usedBy({ ...answers, audits: { state: "loading" } })).toBeNull();
  });
});
