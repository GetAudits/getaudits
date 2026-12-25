import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider, type ApiClient, type Billing } from "@getaudits/host-contract";
import { render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { REQUIRED_FEATURES } from "../src/features";
import { TrialWelcome } from "../src/get-started/TrialWelcome";
import { expectNoAxeViolations } from "./a11y";
import { json } from "./fakeForms";

// 022 T4: the free trial's welcome on Get started (FR-022-04; AC-022-03).

type Totals = { checklists: number; users: number; audits: number };
const inDays = (n: number) => new Date(Date.now() + n * 86_400_000 - 60_000).toISOString();

function show(totals: Totals, billing: Partial<Billing> = {}, owner = true) {
  const calls: string[] = [];
  const apiClient: ApiClient = {
    async fetch(path) {
      calls.push(path);
      if (path.startsWith("/api/forms/checklists?status=published")) return json(200, { total: totals.checklists });
      if (path.startsWith("/api/platform/users")) return json(200, { total: totals.users });
      if (path.startsWith("/api/audits/audits?status=submitted")) return json(200, { total: totals.audits });
      return json(404, {});
    },
  };
  const base = createFakeHost({ features: REQUIRED_FEATURES, apiClient }).host();
  const session = { ...base.session, owner, billing: { expiresAt: inDays(9), paymentState: "ok" as const, readOnly: false, trial: true, ...billing } };
  const view = render(
    <MemoryRouter>
      <HostProvider value={{ ...base, session }}>
        <TrialWelcome />
      </HostProvider>
    </MemoryRouter>,
  );
  return { calls, ...view };
}

describe("trial welcome", () => {
  it("shows the days left and four steps, none done in a new account", async () => {
    const { container, calls } = show({ checklists: 0, users: 1, audits: 0 });
    const card = await screen.findByRole("region", { name: "Your free trial: 9 days left" });
    expect(within(card).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "Pick a template or build a checklist",
      "Invite your team",
      "Run your first audit",
      "See your report",
    ]);
    await waitFor(() => expect(calls).toHaveLength(3));
    expect(within(card).queryByText("Done")).toBeNull();
    expect(within(card).getByRole("link", { name: "See the plans" }).getAttribute("href")).toBe("/configuration/billing");
    await expectNoAxeViolations(container);
  });

  it("marks a step done once its data exists", async () => {
    show({ checklists: 1, users: 1, audits: 0 });
    expect(await screen.findAllByText("Done")).toHaveLength(1);
    expect(screen.getByText("Done").closest("li")!.textContent).toContain("Pick a template");
  });

  it("a submitted audit finishes the last two steps", async () => {
    show({ checklists: 1, users: 3, audits: 1 }, { expiresAt: inDays(1) }, false);
    expect(await screen.findAllByText("Done")).toHaveLength(4);
    expect(screen.getByRole("heading", { name: "Your free trial: 1 day left" })).toBeTruthy();
    expect(screen.queryByRole("link", { name: "See the plans" })).toBeNull();
  });

  it("shows nothing and asks nothing off a trial", () => {
    const { container, calls } = show({ checklists: 0, users: 1, audits: 0 }, { trial: false });
    expect(container.textContent).toBe("");
    expect(calls).toEqual([]);
  });
});
