import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { describe, expect, it } from "vitest";
import App from "../src/App";
import { REQUIRED_FEATURES } from "../src/features";
import { lateness, monthsToShow } from "../src/home/panels";
import { expectNoAxeViolations } from "./a11y";
import { fakeAnalytics, hex, homeModel } from "./fakeAnalytics";

// 007 T17 and T18 (FR-007-01, 02, 06 to 08; AC-007-07, 11).

function Where() {
  const { pathname, search } = useLocation();
  return <output data-testid="where">{`${pathname}${search}`}</output>;
}

function setup(path = "/analytics/", fake = fakeAnalytics(), features = REQUIRED_FEATURES) {
  const host = createFakeHost({ features, apiClient: fake.apiClient }).host();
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

const headings = () => screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent);

describe("analytics home", () => {
  it("shows every panel in the default order with its figures as text", async () => {
    const { view } = setup();
    expect(await screen.findByRole("heading", { level: 2, name: "Most failed questions" })).toBeTruthy();
    expect(headings()).toEqual([
      "Average score by month",
      "Completed audits by month",
      "Lowest locations",
      "My actions",
      "My upcoming audits",
      "Most failed questions",
      "Checklist scores",
      "Audits by score",
      "Audits by status",
    ]);
    const items = (name: string) => within(screen.getByRole("list", { name })).getAllByRole("listitem").map((li) => li.textContent);
    expect(items("Average score by checklist, lowest first")).toEqual(["Kitchen70%"]);
    expect(items("Lowest average scores by location")).toEqual(["North60%"]);
    expect(items("Questions failed most often")).toEqual(["Is the door shut? Kitchen3 of 10"]);
    expect(items("Audits by score")).toEqual(["90% and above3", "70% to 89%5", "Below 70%2"]);
    expect(items("Audits by status")).toEqual(["Completed10", "In progress2", "Scheduled4", "Missed1"]);
    expect(screen.getByText("1 location was not audited in this period.")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Start audit" }).getAttribute("href")).toBe("/audits/start");
    expect(screen.getByRole("link", { name: "Open ACT-7: Fix the door" }).getAttribute("href")).toBe(`/actions/${hex(30)}`);
    expect(screen.getByRole("link", { name: "Start Kitchen at North" }).getAttribute("href")).toContain(`occurrence=${hex(20)}`);
    // The upcoming audit is shown in its location's time zone (09:00 in Kolkata).
    expect(screen.getByText(/7 Jan 2027, 09:00/)).toBeTruthy();
    await expectNoAxeViolations(view.container);
  });

  it("links each figure to its page with the same filters (FR-007-08)", async () => {
    setup("/analytics/?company=" + hex(100) + "&failedOnly=true");
    const link = await screen.findByRole("link", { name: "See failed answers" });
    expect(link.getAttribute("href")).toBe(`/analytics/dashboard?company=${hex(100)}&failedOnly=true`);
    expect(screen.getByRole("link", { name: "Scores by checklist" }).getAttribute("href")).toBe(
      `/analytics/summary?company=${hex(100)}&failedOnly=true&groupBy=checklist`,
    );
  });

  it("asks the service with the address filters and keeps them through More filters and Clear all", async () => {
    const { user, fake } = setup("/analytics/?checklist=" + hex(2));
    await screen.findByRole("heading", { level: 2, name: "Most failed questions" });
    const first = fake.calls.find((c) => c.path === "/api/analytics/home");
    expect(first?.query.getAll("checklist")).toEqual([hex(2)]);
    await user.click(screen.getByRole("button", { name: "More filters" }));
    await user.click(screen.getByText("Failed only"));
    await user.click(screen.getByRole("button", { name: "Apply" }));
    await waitFor(() => expect(screen.getByTestId("where").textContent).toBe(`/analytics/?checklist=${hex(2)}&failedOnly=true`));
    await waitFor(() => expect(fake.calls.filter((c) => c.path === "/api/analytics/home").at(-1)?.query.get("failedOnly")).toBe("true"));
    await user.click(screen.getByRole("button", { name: "Clear all" }));
    await waitFor(() => expect(screen.getByTestId("where").textContent).toBe("/analytics/"));
  });

  it("says why when the address has dates that are not real dates, and Clear all fixes them", async () => {
    const { user } = setup("/analytics/?from=9999-99-99&to=9999-99-99");
    expect((await screen.findByText("The dates in the address are not valid. Choose new dates or press Clear all.")).getAttribute("role")).toBe("alert");
    await user.click(screen.getByRole("button", { name: "Clear all" }));
    await waitFor(() => expect(screen.getByTestId("where").textContent).toBe("/analytics/"));
  });

  it("picks list filters with search and All", async () => {
    const { user } = setup();
    await user.click(await screen.findByRole("button", { name: /^Company:/ }));
    await user.click(screen.getByRole("checkbox", { name: "Acme" }));
    expect((screen.getAllByRole("checkbox", { name: "All" })[0] as HTMLInputElement).checked).toBe(false);
    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.getByTestId("where").textContent).toBe(`/analytics/?company=${hex(100)}`));
  });

  it("keeps a layout with two panels hidden and one moved, and Reset layout restores it (AC-007-07)", async () => {
    const fake = fakeAnalytics();
    const { user, view } = setup("/analytics/", fake);
    await screen.findByRole("heading", { level: 2, name: "Most failed questions" });
    await user.click(screen.getByRole("button", { name: "Customise" }));
    const dialog = await screen.findByRole("dialog", { name: "Customise home" });
    await user.click(within(dialog).getByRole("button", { name: "Hide Start audit button" }));
    await user.click(within(dialog).getByRole("button", { name: "Hide Score and audits by month" }));
    await user.click(within(dialog).getAllByRole("button", { name: /Move .*Lowest locations.* down/ })[0]!);
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(fake.layout().hidden).toEqual(["start", "score_trend"]);
    expect(fake.layout().visible.slice(-2)).toEqual(["score_summary", "audits_summary"]);
    expect(fake.layout().visible.slice(0, 2)).toEqual(["my_actions", "locations_attention"]);
    // Signing in again loads the saved layout.
    view.unmount();
    setup("/analytics/", fake);
    await screen.findByRole("heading", { level: 2, name: "Most failed questions" });
    expect(screen.queryByRole("link", { name: "Start audit" })).toBeNull();
    expect(headings().slice(0, 2)).toEqual(["My actions", "Lowest locations"]);
    await user.click(screen.getByRole("button", { name: "Customise" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Reset layout" }));
    await waitFor(() => expect(headings()[0]).toBe("Average score by month"));
    expect(fake.layout().hidden).toEqual([]);
  });

  it("names a service that could not be reached and keeps the other figures", async () => {
    setup("/analytics/", fakeAnalytics({ home: () => new Response(JSON.stringify(homeModel({ unavailable: ["schedules"], myUpcoming: null })), { status: 200 }) }));
    expect(await screen.findByText(/Schedules could not be reached/)).toBeTruthy();
    expect(await screen.findByText("+2.5 points against the previous period")).toBeTruthy();
  });

  it("explains a failed load with Try again", async () => {
    setup("/analytics/", fakeAnalytics({ home: () => new Response(JSON.stringify({ error: { code: "server_error", message: "Boom", details: null } }), { status: 500 }) }));
    expect(await screen.findByText("Home could not be loaded")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Try again" })).toBeTruthy();
  });

  it("refuses users without analytics access", () => {
    setup("/analytics/", fakeAnalytics(), {});
    expect(screen.getByText("No access to analytics")).toBeTruthy();
  });
});

describe("monthsToShow", () => {
  const year = (from: number) => Array.from({ length: 12 }, (_, i) => ({ month: i, completed: i >= from ? 1 : 0 }));

  it("starts at the first month with an audit and keeps at least six", () => {
    expect(monthsToShow(year(3)).map((p) => p.month)[0]).toBe(3);
    expect(monthsToShow(year(11)).map((p) => p.month)).toEqual([6, 7, 8, 9, 10, 11]);
    expect(monthsToShow(year(12))).toHaveLength(12);
  });
});

describe("lateness", () => {
  it("counts whole days late and says Overdue before the first", () => {
    const now = Date.parse("2027-01-06T12:00:00Z");
    expect(lateness("2027-01-04T10:00:00Z", now)).toBe("2 days late");
    expect(lateness("2027-01-05T10:00:00Z", now)).toBe("1 day late");
    expect(lateness("2027-01-06T10:00:00Z", now)).toBe("Overdue");
    expect(lateness(null, now)).toBe("Overdue");
  });
});

describe("composed home (016 T4)", () => {
  // AC-016-03: four figure tiles first, each panel's link in its header, and a trend with no
  // completed audits says so instead of drawing empty axes.
  it("leads with four figure tiles and puts each panel's link in its header", async () => {
    const { view } = setup();
    await screen.findByRole("heading", { level: 2, name: "Most failed questions" });
    const tiles = screen.getAllByRole("group").filter((g) => g.classList.contains("an-stat"));
    expect(tiles.map((t) => t.querySelector(".an-stat__label")?.textContent)).toEqual(["Average score", "Completed", "In progress", "Missed"]);
    expect(tiles[0]!.querySelector(".an-stat__value")?.textContent).toBe("82.5%");
    expect(within(tiles[0]!).getByText("+2.5 points against the previous period")).toBeTruthy();
    expect(tiles[0]!.querySelector(".ga-score__bar")).toBeTruthy();
    expect(within(tiles[1]!).getByText("10")).toBeTruthy();
    expect(within(tiles[1]!).getByText("+2% against the previous period")).toBeTruthy();
    const trend = screen.getByRole("region", { name: "Average score by month" });
    const head = trend.querySelector(".ga-card__head") as HTMLElement;
    expect(within(head).getByRole("link", { name: "Open trends" })).toBeTruthy();
    expect(within(trend).getByRole("table", { name: "Average score by month" }).textContent).toContain("Jan 202785%");
    const columns = screen.getByRole("list", { name: "Completed audits by month" });
    expect(within(columns).getByText("Dec 2026: 6")).toBeTruthy();
    await expectNoAxeViolations(view.container);
  });

  it("says when the period has no completed audits instead of drawing empty axes", async () => {
    const empty = homeModel({ scoreTrend: [{ month: "2027-01-01", averageScore: null, completed: 0 }] });
    setup("/analytics/", fakeAnalytics({ home: () => new Response(JSON.stringify(empty), { status: 200 }) }));
    const trend = await screen.findByRole("region", { name: "Average score by month" });
    expect(within(trend).getAllByText("No completed audits in this period.").length).toBeGreaterThan(0);
    expect(trend.querySelector("svg.ga-line-chart__svg")).toBeNull();
  });
});
