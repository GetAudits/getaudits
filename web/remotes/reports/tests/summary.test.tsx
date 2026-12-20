import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { REQUIRED_FEATURES } from "../src/features";
import { queryOf } from "../src/shared/download";
import { SummaryPage } from "../src/summary/SummaryPage";
import { expectNoAxeViolations } from "./a11y";
import { CHECKLIST, COMPANY, DEPT, fakeReports, LOCATION } from "./fakeReports";

function setup(options: Parameters<typeof fakeReports>[0] = {}) {
  const fake = fakeReports(options);
  const host = createFakeHost({ features: REQUIRED_FEATURES, apiClient: fake.apiClient }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter>
      <HostProvider value={host}>
        <ToastProvider>
          <SummaryPage />
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { fake, user, view };
}

afterEach(() => vi.restoreAllMocks());

describe("summary reports", () => {
  it("builds a query from the set values only", () => {
    expect(queryOf({ a: "1", b: "", c: null, d: undefined })).toBe("?a=1");
    expect(queryOf({})).toBe("");
  });

  it("shows audit totals, scores by location and checklist, and the most failed questions", async () => {
    const { view } = setup();
    const failed = await screen.findByRole("table", { name: "Most failed questions" });
    expect(within(failed).getByRole("row", { name: /Is the fire door shut\? Fire 2/ })).toBeTruthy();
    expect(within(screen.getByRole("table", { name: "Scores by location" })).getByRole("row", { name: /North 2 80%/ })).toBeTruthy();
    expect(within(screen.getByRole("table", { name: "Scores by checklist" })).getByRole("row", { name: /Fire 3 70%/ })).toBeTruthy();
    expect(screen.getByText("77.5%")).toBeTruthy();
    // Department names come from the platform's lookups.
    expect(within(screen.getByRole("combobox", { name: "Department" })).getByRole("option", { name: "Kitchen" })).toBeTruthy();
    await expectNoAxeViolations(view.container);
  });

  it("applies the filters, narrows locations by company and clears them", async () => {
    const { user, fake } = setup();
    await screen.findByRole("table", { name: "Most failed questions" });
    await user.selectOptions(screen.getByRole("combobox", { name: "Checklist" }), CHECKLIST);
    await user.selectOptions(screen.getByRole("combobox", { name: "Company" }), COMPANY);
    await user.selectOptions(screen.getByRole("combobox", { name: "Location" }), LOCATION);
    await user.selectOptions(screen.getByRole("combobox", { name: "Department" }), DEPT);
    await user.type(screen.getByLabelText("From"), "2027-01-01");
    await user.type(screen.getByLabelText("To"), "2027-01-31");
    await user.click(screen.getByRole("button", { name: "Apply" }));
    expect(await screen.findByText("90%")).toBeTruthy();
    const q = fake.last("GET", "/api/reports/summaries/audits")!.query;
    expect(Object.fromEntries(q)).toEqual({
      checklistId: CHECKLIST,
      companyId: COMPANY,
      locationId: LOCATION,
      departmentId: DEPT,
      from: "2027-01-01",
      to: "2027-01-31",
    });
    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    await waitFor(() => expect([...fake.last("GET", "/api/reports/summaries/audits")!.query.keys()]).toEqual([]));
  });

  it("refuses an end date before the start date", async () => {
    const { user, fake } = setup();
    await screen.findByRole("table", { name: "Most failed questions" });
    const before = fake.calls.length;
    await user.type(screen.getByLabelText("From"), "2027-02-01");
    await user.type(screen.getByLabelText("To"), "2027-01-01");
    await user.click(screen.getByRole("button", { name: "Apply" }));
    expect(await screen.findByText("The end date is before the start date.")).toBeTruthy();
    expect(fake.calls.slice(before).some((c) => c.path === "/api/reports/summaries/audits")).toBe(false);
  });

  it("shows the action summary with status and priority filters", async () => {
    const { user, fake } = setup();
    await screen.findByRole("table", { name: "Most failed questions" });
    await user.click(screen.getByRole("tab", { name: "Actions" }));
    const status = await screen.findByRole("table", { name: "Actions by status" });
    expect(within(status).getByRole("row", { name: /In progress 1/ })).toBeTruthy();
    expect(within(screen.getByRole("table", { name: "Actions by location" })).getByRole("row", { name: /North 3 2/ })).toBeTruthy();
    expect(screen.getByLabelText("Due from")).toBeTruthy();
    await user.selectOptions(screen.getByRole("combobox", { name: "Status" }), "open");
    await user.selectOptions(screen.getByRole("combobox", { name: "Priority" }), "High");
    await user.click(screen.getByRole("button", { name: "Apply" }));
    await waitFor(() => {
      const q = fake.last("GET", "/api/reports/summaries/actions")!.query;
      expect(q.get("status")).toBe("open");
      expect(q.get("priority")).toBe("High");
    });
  });

  it("downloads the summary as CSV and PDF with the applied filters", async () => {
    const { user, fake } = setup();
    const created = vi.fn(() => "blob:summary");
    Object.assign(URL, { createObjectURL: created, revokeObjectURL: vi.fn() });
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
    await screen.findByRole("table", { name: "Most failed questions" });
    await user.selectOptions(screen.getByRole("combobox", { name: "Checklist" }), CHECKLIST);
    await user.click(screen.getByRole("button", { name: "Apply" }));
    await user.click(screen.getByRole("button", { name: "Download CSV" }));
    await waitFor(() => expect(click).toHaveBeenCalledTimes(1));
    expect(fake.last("GET", "/api/reports/summaries/audits/csv")!.query.get("checklistId")).toBe(CHECKLIST);
    await user.click(screen.getByRole("button", { name: "Download PDF" }));
    await waitFor(() => expect(click).toHaveBeenCalledTimes(2));
    expect(fake.last("GET", "/api/reports/summaries/audits/pdf")).toBeTruthy();
  });

  it("shows an error with a way to try again", async () => {
    setup({ summaryError: true });
    expect(await screen.findByText("The summary could not be loaded")).toBeTruthy();
    expect(screen.getByRole("button", { name: /Try again/ })).toBeTruthy();
  });
});
