import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../src/App";
import { REQUIRED_FEATURES } from "../src/features";
import { expectNoAxeViolations } from "./a11y";
import { AUDIT, fakeReports, json, problem, reportModel } from "./fakeReports";

function setup(options: Parameters<typeof fakeReports>[0] = {}, features: Record<string, string[]> = REQUIRED_FEATURES) {
  const fake = fakeReports(options);
  const host = createFakeHost({ features, apiClient: fake.apiClient }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter initialEntries={[`/reports/${AUDIT}`]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Routes>
            <Route path="/reports/*" element={<App />} />
          </Routes>
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { fake, user, view };
}

afterEach(() => vi.restoreAllMocks());

describe("report of one audit", () => {
  it("shows the parts in the order the settings give, with the failed answers", async () => {
    const { view } = setup();
    const report = await screen.findByRole("article", { name: "Audit report AUD-000005" });
    const headings = within(report)
      .getAllByRole("heading", { level: 2 })
      .map((h) => h.textContent);
    expect(headings).toEqual(["Score history", "Summary", "Score by section", "Failed answers", "Answers", "Actions", "Setup"]);
    expect(within(report).getByText("Site One scored 66.7% (Poor) on Fire safety, with 1 failed answer.")).toBeTruthy();
    // AC-014-06: the header score is the kit Instrument with the same figure the audit shows.
    expect(report.querySelector(".ga-instrument")!.textContent).toBe("66.7%2 of 3, Poor");
    const failed = within(report).getByRole("region", { name: "Failed answers" });
    expect(within(failed).getByText("Is the fire door shut?")).toBeTruthy();
    // A note is text, never markup.
    expect(within(failed).getByText("Note: <b>Wedged</b> open")).toBeTruthy();
    expect(within(report).getByText("For internal use only.")).toBeTruthy();
    await expectNoAxeViolations(view.container);
  });

  it("follows a different order and hides parts the settings leave out", async () => {
    setup({ report: () => json(200, reportModel({ parts: ["header", "actions", "summary"] })) });
    const report = await screen.findByRole("article", { name: "Audit report AUD-000005" });
    const headings = within(report)
      .getAllByRole("heading", { level: 2 })
      .map((h) => h.textContent);
    expect(headings).toEqual(["Actions", "Summary"]);
    expect(within(report).queryByText("For internal use only.")).toBeNull();
  });

  it("opens the PDF and makes a link to share", async () => {
    const { user, fake } = setup();
    const open = vi.spyOn(window, "open").mockReturnValue(null);
    await screen.findByRole("article", { name: "Audit report AUD-000005" });
    await user.click(screen.getByRole("button", { name: "Download PDF" }));
    await waitFor(() => expect(open).toHaveBeenCalledWith("https://files.example.test/report.pdf", "_blank", "noopener"));
    await user.click(screen.getByRole("button", { name: "Share link" }));
    const link = await screen.findByRole("textbox", { name: "Link to this report (works for 7 days)" });
    expect((link as HTMLInputElement).value).toBe(new URL("/api/reports/files/tok", window.location.origin).href);
    expect(fake.last("POST", `/api/reports/reports/${AUDIT}/link`)).toBeTruthy();
  });

  it("explains a withdrawn report and offers no retry", async () => {
    setup({ report: () => problem(410, "report_withdrawn", "Withdrawn") });
    expect(await screen.findByText("This report is not available")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Try again/ })).toBeNull();
    expect(screen.getByRole("link", { name: "Back to summary reports" })).toBeTruthy();
  });

  it("says when the caller has no access to reports", async () => {
    setup({}, {});
    expect(await screen.findByText("No access to reports")).toBeTruthy();
  });
});
