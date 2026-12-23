import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../src/App";
import { ANALYTICS, REQUIRED_FEATURES } from "../src/features";
import { draftProblems } from "../src/pages/SearchPage";
import { expectNoAxeViolations } from "./a11y";
import { fakeAnalytics, hex } from "./fakeAnalytics";

// 007 T20 part 2 (FR-007-21 to 29; AC-007-06): smart and dynamic search, export, insights, settings.

function setup(path: string, features: Record<string, string[]> = REQUIRED_FEATURES, fake = fakeAnalytics()) {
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
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { fake, user, view };
}

const VIEW_ONLY = { "feat:analytics": [ANALYTICS.view] };
const last = (fake: ReturnType<typeof fakeAnalytics>, path: string) => fake.calls.filter((c) => c.path === path).at(-1);

describe("smart search (FR-007-21)", () => {
  it("checks each condition before sending, then lists the audits found", async () => {
    const { user, view, fake } = setup("/analytics/search");
    await user.click(await screen.findByRole("button", { name: "Add filter" }));
    await user.click(screen.getByRole("button", { name: "Search" }));
    expect((await screen.findByRole("alert")).textContent).toContain("Condition 1, value: Enter a value.");
    expect(screen.getByLabelText("Value 1 (required)").getAttribute("aria-invalid")).toBe("true");
    expect(screen.getByLabelText("Value 1 (required)")).toHaveProperty("required", true);
    expect(last(fake, "/api/analytics/search/audits")).toBeUndefined();

    await user.type(screen.getByLabelText("Value 1 (required)"), "60");
    await user.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(last(fake, "/api/analytics/search/audits")).toBeDefined());
    expect(last(fake, "/api/analytics/search/audits")?.body).toEqual({ conditions: [{ field: "score", op: "lt", value: 60 }] });
    const found = await screen.findByRole("link", { name: "R-0030" });
    expect(found.getAttribute("href")).toBe(`/reports/${hex(30)}`);
    // AC-014-06: the score is the kit Instrument with the same figure as audits and reports.
    expect(found.closest("tr")!.querySelector(".ga-instrument")!.textContent).toBe("55%");
    await expectNoAxeViolations(view.container);

    await user.click(screen.getByRole("button", { name: "Clear" }));
    expect(screen.queryByRole("link", { name: "R-0030" })).toBeNull();
  });

  it("offers the conditions that suit each field and asks for both values of Between", async () => {
    const { user } = setup("/analytics/search");
    await user.click(await screen.findByRole("button", { name: "Add filter" }));
    await user.selectOptions(screen.getByLabelText("Field 1"), "checklist");
    const ops = within(screen.getByLabelText("Condition 1")).getAllByRole("option").map((o) => o.textContent);
    expect(ops).toEqual(["Equals", "Not equal", "Contains", "Is empty"]);
    expect(draftProblems({ id: 1, field: "score", op: "between", value: "10", value2: "" })).toEqual({ value2: "Enter a value." });
    expect(draftProblems({ id: 1, field: "score", op: "gt", value: "ten", value2: "" })).toEqual({ value: "Enter a number." });
    expect(draftProblems({ id: 1, field: "auditDate", op: "empty", value: "", value2: "" })).toEqual({});
  });
});

describe("dynamic search (FR-007-22)", () => {
  it("narrows by checklist, section and question, and lists matching answers", async () => {
    const { user, view, fake } = setup("/analytics/search/answers");
    const checklist = await screen.findByLabelText(/^Checklist/);
    await screen.findByRole("option", { name: "Kitchen" });
    await user.selectOptions(checklist, hex(2));
    await waitFor(() => expect(last(fake, "/api/analytics/search/answers/questions")?.query.get("checklistId")).toBe(hex(2)));
    const property = await screen.findByLabelText("Search property");
    expect(within(property).getAllByRole("option").map((o) => o.textContent)).toEqual(["Any question", "Fridge below 5 C?", "Floor clean?"]);
    await user.selectOptions(property, "q1");
    await user.type(screen.getByLabelText("Answer"), "No");
    await user.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(last(fake, "/api/analytics/search/answers")).toBeDefined());
    const sent = last(fake, "/api/analytics/search/answers")?.query;
    expect(sent?.get("checklistId")).toBe(hex(2));
    expect(sent?.get("questionId")).toBe("q1");
    expect(sent?.get("value")).toBe("No");
    expect(await screen.findByText("Seal broken")).toBeTruthy();
    await expectNoAxeViolations(view.container);
  });
});

describe("export (FR-007-23, 24)", () => {
  afterEach(() => vi.restoreAllMocks());

  it("views the first rows and downloads the CSV with its byte order mark", async () => {
    const created: Blob[] = [];
    URL.createObjectURL = vi.fn((b: Blob) => {
      created.push(b);
      return "blob:export";
    }) as typeof URL.createObjectURL;
    URL.revokeObjectURL = vi.fn();
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    const { user, view, fake } = setup("/analytics/export");
    expect(await screen.findByText("Press View to see the first rows")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "View" }));
    const table = await screen.findByRole("table", { name: /Audit results: first rows/ });
    expect(await within(table).findByText("R-0030")).toBeTruthy();
    expect(screen.getByText("Showing 1 of 1 rows.")).toBeTruthy();
    await expectNoAxeViolations(view.container);

    await user.click(screen.getByRole("button", { name: "Export" }));
    await waitFor(() => expect(click).toHaveBeenCalled());
    expect(last(fake, "/api/analytics/export/csv")?.query.get("type")).toBe("audits");
    const bytes = new Uint8Array(await (created[0] as Blob).arrayBuffer());
    expect([...bytes.slice(0, 3)]).toEqual([0xef, 0xbb, 0xbf]);
  });

  it("asks to narrow the filter when an export is too large", async () => {
    const { user } = setup("/analytics/export?type=answers");
    await user.click(await screen.findByRole("button", { name: "Export" }));
    expect(await screen.findByRole("alert")).toHaveProperty("textContent", "An export holds at most 50,000 rows and this filter has 60,000. Narrow the filter.");
  });

  it("offers View but not Export without the export permission", async () => {
    setup("/analytics/export", VIEW_ONLY);
    expect(await screen.findByRole("button", { name: "View" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Export" })).toBeNull();
    expect(screen.getByText("Exporting needs a Full licence. Ask an administrator.")).toBeTruthy();
  });
});

describe("insights (FR-007-25 to 28)", () => {
  it("shows the schedule counts and a 70% completion rate (AC-007-06)", async () => {
    const { view } = setup("/analytics/insights/schedules");
    const figures = await screen.findByText("Completion rate", { selector: "dt" });
    expect(figures.nextElementSibling?.textContent).toBe("70%");
    const expected: [string, string][] = [
      ["Planned", "10"],
      ["Completed on time", "6"],
      ["Completed late", "1"],
      ["Missed", "2"],
      ["Skipped", "1"],
    ];
    for (const [label, value] of expected) {
      expect(screen.getByText(label, { selector: "dt" }).nextElementSibling?.textContent).toBe(value);
    }
    expect(screen.getByRole("link", { name: "Schedules" }).getAttribute("aria-current")).toBe("page");
    await expectNoAxeViolations(view.container);
  });

  it("lists locations not audited, and names a service that could not be reached", async () => {
    setup("/analytics/insights/locations");
    const row = await screen.findByRole("rowheader", { name: "South" });
    expect(within(row.closest("tr") as HTMLElement).getByText("Never")).toBeTruthy();
    expect(screen.getByRole("status").textContent).toContain("Not available right now: Actions.");
  });

  it("shows action insights by week, by priority and the locations with most open actions", async () => {
    const { view } = setup("/analytics/insights/actions");
    expect((await screen.findByText("Repeat actions", { selector: "dt" })).nextElementSibling?.textContent).toBe("1");
    const priority = screen.getByRole("rowheader", { name: "High" }).closest("tr") as HTMLElement;
    expect(within(priority).getByText("3.5")).toBeTruthy();
    expect(screen.getByRole("table", { name: "Locations with the most open actions" })).toBeTruthy();
    await expectNoAxeViolations(view.container);
  });

  it("opens audit insights from the Insights menu entry", async () => {
    const { user } = setup("/analytics/insights/audits");
    expect(await screen.findByText("Failed audits", { selector: "dt" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Insights" }).getAttribute("aria-current")).toBe("page");
    await user.click(screen.getByRole("link", { name: "Locations" }));
    expect(await screen.findByRole("rowheader", { name: "South" })).toBeTruthy();
  });
});

describe("settings (FR-007-29)", () => {
  it("lets a Full licence include audits in progress, and saves it", async () => {
    const { user, view, fake } = setup("/analytics/settings");
    const box = await screen.findByRole("checkbox", { name: "Include audits in progress in volume figures" });
    const save = screen.getByRole("button", { name: "Save" });
    expect((save as HTMLButtonElement).disabled).toBe(true);
    await user.click(box);
    await user.click(save);
    await waitFor(() => expect(fake.settings().includeInProgress).toBe(true));
    expect(await screen.findByText("Analytics settings saved. They apply the next time a page loads.")).toBeTruthy();
    await expectNoAxeViolations(view.container);
  });

  it("hides the Settings menu entry and form without a Full licence", async () => {
    setup("/analytics/settings", VIEW_ONLY);
    expect(await screen.findByText("Only Full licences can change analytics settings")).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Settings" })).toBeNull();
    expect(screen.queryByRole("checkbox")).toBeNull();
  });
});
