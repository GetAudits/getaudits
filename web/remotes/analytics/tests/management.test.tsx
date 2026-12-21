import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider, type ApiClient } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { describe, expect, it } from "vitest";
import App from "../src/App";
import { ANALYTICS, REQUIRED_FEATURES } from "../src/features";
import { difference } from "../src/pages/ManagementPage";
import { expectNoAxeViolations } from "./a11y";
import { fakeAnalytics, hex } from "./fakeAnalytics";

// 009 T13 (FR-009-14 to 17; AC-009-11): Management view and Configuration health pages.

function Where() {
  const { pathname, search } = useLocation();
  return <output data-testid="where">{`${pathname}${search}`}</output>;
}

function setup(path: string, features: Record<string, string[]> = REQUIRED_FEATURES, client?: ApiClient) {
  const fake = fakeAnalytics();
  const host = createFakeHost({ features, apiClient: client ?? fake.apiClient }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter initialEntries={[path]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Routes>
            <Route path="/analytics/*" element={<App />} />
            <Route path="*" element={null} />
          </Routes>
          <Where />
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { fake, user, view };
}

const where = () => screen.getByTestId("where").textContent ?? "";
const VIEW_ONLY = { "feat:analytics": [ANALYTICS.view] };

describe("management view", () => {
  it("lists managers with region and team figures, and drills down to locations with the filters kept (FR-009-14)", async () => {
    const { user, view, fake } = setup("/analytics/management?from=2026-12-01&to=2027-01-06");
    const table = await screen.findByRole("table", { name: "Managers and their teams' figures" });
    const meg = within(table).getByRole("row", { name: /Meg/ });
    expect(within(meg).getByText("North region")).toBeTruthy();
    expect(within(meg).getByText("70%")).toBeTruthy();
    expect(within(table).getByRole("row", { name: /Max/ }).textContent).toContain("No region");
    expect(fake.calls.find((c) => c.path === "/api/analytics/management/managers")?.query.get("from")).toBe("2026-12-01");
    await expectNoAxeViolations(view.container);

    await user.click(within(meg).getByRole("link", { name: "Meg" }));
    expect(await screen.findByRole("heading", { name: "Meg's team by location" })).toBeTruthy();
    expect(where()).toContain(`/analytics/management/managers/${hex(70)}?`);
    expect(where()).toContain("from=2026-12-01");
    expect(screen.getByRole("row", { name: /North/ }).textContent).toContain("2");
    await expectNoAxeViolations(view.container);
    await user.click(screen.getByRole("link", { name: "Back to the management view" }));
    expect(await screen.findByRole("table", { name: "Managers and their teams' figures" })).toBeTruthy();
  });

  it("shows contracts by third party organisation (FR-009-15)", async () => {
    const { user, view } = setup("/analytics/management");
    await screen.findByRole("table", { name: "Managers and their teams' figures" });
    await user.click(screen.getByRole("tab", { name: "Contracts" }));
    const table = await screen.findByRole("table", { name: "Third party organisations' actions" });
    expect(within(table).getByRole("row", { name: /fixit.example/ }).textContent).toContain("2 days");
    expect(within(table).getByRole("row", { name: /acme-contractors.example/ }).textContent).toContain("No data");
    expect(where()).toContain("tab=contracts");
    await expectNoAxeViolations(view.container);
  });

  it("benchmarks each location against all locations and its region, with the direction in words (FR-009-16)", async () => {
    const { view } = setup("/analytics/management?tab=benchmarking");
    const table = await screen.findByRole("table", { name: "Each location against all locations and its region" });
    const north = within(table).getByRole("row", { name: /North/ });
    expect(north.textContent).toContain("+2.5 (above)");
    expect(north.textContent).toContain("-10 (below)");
    expect(within(screen.getByRole("group", { name: "All locations" })).getByText("67.5%")).toBeTruthy();
    expect(screen.queryByText(/^Showing /)).toBeNull();
    await expectNoAxeViolations(view.container);
  });

  it("says when only the first locations are listed (CodeAnt on #412)", async () => {
    const fake = fakeAnalytics();
    const apiClient = {
      fetch: async (path: string, init?: RequestInit) => {
        const res = await fake.apiClient.fetch(path, init);
        if (!path.includes("/management/benchmarking")) return res;
        const body = (await res.json()) as Record<string, unknown>;
        return new Response(JSON.stringify({ ...body, total: 6200 }), { status: 200, headers: { "Content-Type": "application/json" } });
      },
    };
    setup("/analytics/management?tab=benchmarking", REQUIRED_FEATURES, apiClient);
    expect(await screen.findByText(/^Showing 1 of 6,200 locations, in name order\./)).toBeTruthy();
  });

  it("names the metric in each difference column header (CodeAnt on #413)", async () => {
    setup("/analytics/management?tab=benchmarking");
    const table = await screen.findByRole("table", { name: "Each location against all locations and its region" });
    for (const name of ["Average score against all", "Average score against region", "Failure rate against all", "Closed on time against all"]) {
      expect(within(table).getByRole("columnheader", { name })).toBeTruthy();
    }
    expect(within(table).queryByRole("columnheader", { name: "Against all" })).toBeNull();
  });

  it("words a one day average in the singular (CodeAnt on #413)", async () => {
    const fake = fakeAnalytics();
    const apiClient = {
      fetch: async (path: string, init?: RequestInit) => {
        const res = await fake.apiClient.fetch(path, init);
        if (!path.includes("/management/contracts")) return res;
        const body = (await res.json()) as { items: Record<string, unknown>[] };
        const items = body.items.map((r, i) => (i === 0 ? { ...r, averageDaysToClose: 1 } : r));
        return new Response(JSON.stringify({ ...body, items }), { status: 200, headers: { "Content-Type": "application/json" } });
      },
    };
    setup("/analytics/management?tab=contracts", REQUIRED_FEATURES, apiClient);
    const table = await screen.findByRole("table");
    const row = within(table).getByRole("row", { name: /fixit.example/ });
    expect(row.textContent).toContain("1 day");
    expect(row.textContent).not.toContain("1 days");
  });

  it("explains empty action figures on the drill down (CodeAnt on #413)", async () => {
    const fake = fakeAnalytics();
    const apiClient = {
      fetch: async (path: string, init?: RequestInit) => {
        const res = await fake.apiClient.fetch(path, init);
        if (!path.includes("/locations")) return res;
        const body = (await res.json()) as { items: Record<string, unknown>[] };
        const items = body.items.map((r) => ({ ...r, overdueActions: null, repeatFailures: null }));
        return new Response(JSON.stringify({ ...body, items }), { status: 200, headers: { "Content-Type": "application/json" } });
      },
    };
    setup(`/analytics/management/managers/${hex(70)}`, REQUIRED_FEATURES, apiClient);
    expect(await screen.findByText("Action figures need access to Actions.")).toBeTruthy();
  });

  it("is only for Full licences, and the menu hides it from others", async () => {
    setup("/analytics/management", VIEW_ONLY);
    expect(await screen.findByText("Only Full licences can see the management view")).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Management view" })).toBeNull();
    expect(screen.queryByRole("link", { name: "Configuration health" })).toBeNull();
  });

  it("words differences with their direction", () => {
    expect(difference(0)).toBe("Same");
    expect(difference(null)).toBe("No data");
    expect(difference(3)).toBe("+3 (above)");
  });
});

describe("configuration health", () => {
  it("says the checks have not run, then re-runs them and lists gaps with fix links (FR-009-17)", async () => {
    const { user, view, fake } = setup("/analytics/configuration-health");
    expect(await screen.findByText("The checks have not run yet. Select Re-run check to run them now.")).toBeTruthy();
    expect(screen.getAllByText("Not run yet")).toHaveLength(5);
    await expectNoAxeViolations(view.container);

    await user.click(screen.getByRole("button", { name: "Re-run check" }));
    expect(await screen.findByText("Needs attention")).toBeTruthy();
    expect(fake.calls.some((c) => c.method === "POST" && c.path === "/api/analytics/configuration-health/run")).toBe(true);
    const gaps = screen.getByRole("list", { name: "Locations with no assignee rule: gaps" });
    const fix = within(gaps).getByRole("link", { name: "Fix South" });
    expect(fix.getAttribute("href")).toBe("/actions/assignees");
    expect(screen.getByText("and 50 more not listed here.")).toBeTruthy();
    expect(screen.getByText(/The schedules service cannot be reached\./)).toBeTruthy();
    expect(screen.getAllByText("No gaps")).toHaveLength(3);
    expect(screen.getByText(/by Ada Lovelace/)).toBeTruthy();
    await expectNoAxeViolations(view.container);

    await user.click(fix);
    expect(where()).toBe("/actions/assignees");
  });

  it("is only for Full licences", async () => {
    setup("/analytics/configuration-health", VIEW_ONLY);
    expect(await screen.findByText("Only Full licences can see configuration health")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Re-run check" })).toBeNull();
  });
});
