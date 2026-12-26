import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Link, MemoryRouter, Route, Routes, useLocation } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../src/App";
import { REQUIRED_FEATURES } from "../src/features";
import { expectNoAxeViolations } from "./a11y";
import { fakeAnalytics, hex, TRENDS } from "./fakeAnalytics";

// 007 T19 (FR-007-09 to 14; AC-007-02): dashboard, summary, trends, performance and
// performance analysis pages.

function Where() {
  const { pathname, search } = useLocation();
  return (
    <>
      <output data-testid="where">{`${pathname}${search}`}</output>
      {/* What a side menu link does (017): opens a page with no query. */}
      <Link to="/analytics/trends">Menu: Trends</Link>
    </>
  );
}

function setup(path: string, fake = fakeAnalytics()) {
  const host = createFakeHost({ features: REQUIRED_FEATURES, apiClient: fake.apiClient }).host();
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
const last = (fake: ReturnType<typeof fakeAnalytics>, path: string) => fake.calls.filter((c) => c.path === path).at(-1);

afterEach(() => vi.restoreAllMocks());

describe("analytics pages", () => {
  it("lists questions with answered, failed and failure rate, and links each to its comments (AC-007-02)", async () => {
    const { view, fake } = setup(`/analytics/dashboard?checklist=${hex(1)}`);
    const link = await screen.findByRole("link", { name: "Floor clean?" });
    const row = link.closest("tr") as HTMLElement;
    expect(within(row).getByText("75%")).toBeTruthy();
    expect(within(row).getByText("4")).toBeTruthy();
    expect(within(row).getByText("3")).toBeTruthy();
    expect(last(fake, "/api/analytics/dashboard/questions")?.query.get("checklist")).toBe(hex(1));
    await expectNoAxeViolations(view.container);
    expect(link.getAttribute("href")).toBe(`/analytics/dashboard/${hex(1)}/q1?checklist=${hex(1)}`);
  });

  it("opens the dashboard on the Summary totals for the same filters (AC-018-01)", async () => {
    const { fake } = setup(`/analytics/dashboard?checklist=${hex(1)}`);
    const completed = await screen.findByRole("group", { name: "Audits completed" });
    expect(within(completed).getByText("5")).toBeTruthy();
    const score = screen.getByRole("group", { name: "Average score" });
    expect(score.querySelector(".an-stat__value")?.textContent).toBe("81%");
    expect(screen.getByRole("group", { name: "Failed answers" })).toBeTruthy();
    expect(last(fake, "/api/analytics/summary")?.query.get("checklist")).toBe(hex(1));
  });

  it("asks for every page size it offers", async () => {
    const { user, fake } = setup("/analytics/dashboard", fakeAnalytics({ questions: 300 }));
    const size = await screen.findByLabelText<HTMLSelectElement>("Rows per page");
    for (const value of [...size.options].map((o) => o.value).reverse()) {
      await user.selectOptions(screen.getByLabelText("Rows per page"), value);
      await waitFor(() => expect(last(fake, "/api/analytics/dashboard/questions")?.query.get("size")).toBe(value));
    }
  });

  it("sorts on the server and keeps the sort in the address", async () => {
    const { user, fake } = setup("/analytics/dashboard");
    await screen.findByRole("link", { name: "Floor clean?" });
    await user.click(screen.getByRole("button", { name: /Answered/ }));
    await waitFor(() => expect(where()).toBe("/analytics/dashboard?sort=answered&order=asc"));
    await waitFor(() => expect(last(fake, "/api/analytics/dashboard/questions")?.query.get("sort")).toBe("answered"));
    expect(last(fake, "/api/analytics/dashboard/questions")?.query.get("order")).toBe("asc");
  });

  it("shows a question's answers as a chart with numbers and its comments linked to their audits (FR-007-10)", async () => {
    const { view } = setup(`/analytics/dashboard/${hex(1)}/q1`);
    expect(await screen.findByRole("heading", { level: 1, name: "Floor clean?" })).toBeTruthy();
    expect(screen.getByText("No (75%)")).toBeTruthy();
    expect(screen.getByText("Spill near the door")).toBeTruthy();
    expect(screen.getByRole("link", { name: "AUD-9" }).getAttribute("href")).toBe(`/audits/${hex(9)}`);
    await expectNoAxeViolations(view.container);
  });

  it("groups the summary with a total row and downloads the same table as CSV (FR-007-11)", async () => {
    const created: Blob[] = [];
    URL.createObjectURL = vi.fn((b: Blob) => {
      created.push(b);
      return "blob:summary";
    }) as typeof URL.createObjectURL;
    URL.revokeObjectURL = vi.fn();
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    const { view, user, fake } = setup("/analytics/summary");
    const total = await screen.findByRole("rowheader", { name: "Total" });
    expect(within(total.closest("tr") as HTMLElement).getByText("5")).toBeTruthy();
    await expectNoAxeViolations(view.container);
    await user.click(screen.getByRole("button", { name: "By checklist" }));
    await waitFor(() => expect(where()).toBe("/analytics/summary?groupBy=checklist"));
    await waitFor(() => expect(last(fake, "/api/analytics/summary")?.query.get("groupBy")).toBe("checklist"));
    await user.click(screen.getByRole("button", { name: "Export CSV" }));
    await waitFor(() => expect(click).toHaveBeenCalled());
    expect(last(fake, "/api/analytics/summary/csv")?.query.get("groupBy")).toBe("checklist");
    const bytes = new Uint8Array(await (created[0] as Blob).arrayBuffer());
    expect([...bytes.slice(0, 3)]).toEqual([0xef, 0xbb, 0xbf]); // byte order mark kept
    expect(await created[0]?.text()).toContain("North,3");
    expect(await screen.findByText("Summary downloaded.")).toBeTruthy();
  });

  it("draws trends as a chart and lists them as a table, by month or week (FR-007-12)", async () => {
    const { view, user, fake } = setup("/analytics/trends");
    const figure = await screen.findByRole("figure", { name: "Share of answers" });
    // Yes 5 of 7 and 7 of 8 answers; the headline figure covers both months.
    const table1 = screen.getByRole("table", { name: "Share of answers" });
    expect(within(table1).getAllByRole("row")[1]?.textContent).toBe("Dec 202671.4%28.6%");
    expect(figure.querySelectorAll("path.ga-line").length).toBeGreaterThan(0);
    expect(within(screen.getByRole("group", { name: "Yes" })).getByText("80%")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Count" }));
    expect(await screen.findByRole("figure", { name: "Times picked" })).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Share" }));
    await expectNoAxeViolations(view.container);
    await user.click(within(screen.getByRole("tablist", { name: "View" })).getByRole("tab", { name: "Table" }));
    await waitFor(() => expect(where()).toBe("/analytics/trends?view=table"));
    const table = await screen.findByRole("table", { name: /Times each choice was picked per month/ });
    expect(within(table).getAllByRole("row")).toHaveLength(5);
    await user.click(screen.getByRole("button", { name: "By week" }));
    await waitFor(() => expect(last(fake, "/api/analytics/trends")?.query.get("interval")).toBe("week"));
    await user.selectOptions(screen.getByLabelText("Choice pattern"), "failed");
    await user.type(screen.getByLabelText("Choice text"), "No");
    await user.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(last(fake, "/api/analytics/trends")?.query.get("choiceText")).toBe("No"));
    expect(last(fake, "/api/analytics/trends")?.query.get("pattern")).toBe("failed");
  });

  it("explains the Other line when more than 10 choices were picked, even with 11", async () => {
    // 11 choices: 10 drawn plus Other, so the series and chart are both 11 long (CodeAnt, PR #368).
    const many = Array.from({ length: 11 }, (_, i) => ({ label: `Choice ${i + 1}`, counts: [11 - i, 1] }));
    const fake = fakeAnalytics();
    const base = fake.apiClient.fetch.bind(fake.apiClient);
    fake.apiClient.fetch = async (path: string, init?: RequestInit) => {
      if (path.startsWith("/api/analytics/trends")) {
        const chart = [...many.slice(0, 10), { label: "Other", counts: [3, 2] }];
        return new Response(JSON.stringify({ ...TRENDS, series: many, chart, truncated: false }), { status: 200 });
      }
      return base(path, init);
    };
    setup("/analytics/trends", fake);
    expect(await screen.findByText("The 10 most picked choices are drawn; the rest are grouped as Other.")).toBeTruthy();
  });

  it("compares the period with the previous one, with the trend in words (FR-007-13)", async () => {
    const { view } = setup("/analytics/performance");
    const north = (await screen.findByRole("rowheader", { name: "North" })).closest("tr") as HTMLElement;
    expect(within(north).getByText("Rising")).toBeTruthy();
    expect(within(north).getByText("+5")).toBeTruthy();
    expect(within(north).getByText("-2")).toBeTruthy();
    const south = screen.getByRole("rowheader", { name: "South" }).closest("tr") as HTMLElement;
    expect(within(south).getAllByText("No earlier data").length).toBeGreaterThan(0);
    expect(screen.getByText(/8 Dec 2026 to 6 Jan 2027, against 8 Nov 2026 to 7 Dec 2026/)).toBeTruthy();
    await expectNoAxeViolations(view.container);
  });

  it("groups by auditor and limits to the chosen auditors (FR-007-14)", async () => {
    const { view, user, fake } = setup("/analytics/performance/auditors");
    const asha = (await screen.findByRole("rowheader", { name: "Asha" })).closest("tr") as HTMLElement;
    expect(within(asha).getByText("1 h 5 min")).toBeTruthy();
    expect(within(asha).getByText("75%")).toBeTruthy();
    await expectNoAxeViolations(view.container);
    await user.click(screen.getByRole("button", { name: /^Auditors:/ }));
    await user.click(screen.getByRole("checkbox", { name: "Ben" }));
    await waitFor(() => expect(where()).toBe(`/analytics/performance/auditors?auditor=${hex(6)}`));
    await waitFor(() => expect(last(fake, "/api/analytics/performance/auditors")?.query.getAll("auditor")).toEqual([hex(6)]));
    await waitFor(() => expect(screen.queryByRole("rowheader", { name: "Asha" })).toBeNull());
  });

  it("keeps the filters, and only the filters, when moving between pages", async () => {
    const { user } = setup(`/analytics/summary?groupBy=checklist&company=${hex(2)}`);
    await screen.findByRole("rowheader", { name: "Total" });
    // AC-017-05: a menu link carries no query; the page gets the last filters back, and only them.
    await user.click(screen.getByRole("link", { name: "Menu: Trends" }));
    await waitFor(() => expect(where()).toBe(`/analytics/trends?company=${hex(2)}`));
  });
});
