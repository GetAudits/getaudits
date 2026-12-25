import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { describe, expect, it } from "vitest";
import App from "../src/App";
import { REQUIRED_FEATURES } from "../src/features";
import { fakeAnalytics, hex } from "./fakeAnalytics";

// 007 T17 follow-up: CodeAnt AI review findings on PR #363 (filter visibility and focus).

function Where() {
  const { pathname, search } = useLocation();
  return <output data-testid="where">{`${pathname}${search}`}</output>;
}

function setup(path: string, fake = fakeAnalytics()) {
  const host = createFakeHost({ features: REQUIRED_FEATURES, apiClient: fake.apiClient }).host();
  const user = userEvent.setup();
  render(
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
  return { fake, user };
}

const TWO_COMPANIES = {
  companies: [
    { id: hex(100), name: "Acme" },
    { id: hex(101), name: "Bolt" },
  ],
  locations: [
    { id: hex(3), name: "North", companyId: hex(100) },
    { id: hex(4), name: "South", companyId: hex(101) },
  ],
};

describe("filter panel", () => {
  it("keeps chosen items listed whatever the search text, and shows chosen items no longer offered", async () => {
    const { user } = setup(`/analytics/?checklist=${hex(2)}&checklist=${hex(99)}`);
    await user.click(await screen.findByRole("button", { name: /^Checklist:/ }));
    await user.type(screen.getByRole("searchbox", { name: "Search checklist" }), "zzz");
    expect((screen.getByRole("checkbox", { name: "Kitchen" }) as HTMLInputElement).checked).toBe(true);
    const gone = screen.getByRole("checkbox", { name: "No longer available" }) as HTMLInputElement;
    expect(gone.checked).toBe(true);
    await user.click(gone);
    // The filter applies when its popover closes (018). The unticked item leaves the searched
    // list, taking focus with it, so close with Done.
    await user.click(screen.getByRole("button", { name: "Done" }));
    await waitFor(() => expect(screen.getByTestId("where").textContent).toBe(`/analytics/?checklist=${hex(2)}`));
  });

  it("filters by person seen when people are recorded, and hides the filter otherwise (009 FR-009-26)", async () => {
    const { user, fake } = setup("/analytics/", fakeAnalytics({ options: { peopleSeen: [{ id: hex(61), name: "Ana Diaz" }] } }));
    await user.click(await screen.findByRole("button", { name: "More filters" }));
    await user.click(screen.getByRole("button", { name: /^Person seen:/ }));
    await user.click(screen.getByRole("checkbox", { name: "Ana Diaz" }));
    await user.keyboard("{Escape}");
    await user.click(screen.getByRole("button", { name: "Apply" }));
    await waitFor(() => expect(screen.getByTestId("where").textContent).toBe(`/analytics/?personSeen=${hex(61)}`));
    await waitFor(() => expect(fake.calls.some((c) => c.query.get("personSeen") === hex(61))).toBe(true));
  });

  it("shows no person seen filter when nobody is recorded", async () => {
    setup("/analytics/");
    await screen.findByRole("button", { name: /^Checklist:/ });
    expect(screen.queryByText("Person seen:", { exact: false })).toBeNull();
  });

  it("drops chosen locations of companies no longer chosen", async () => {
    const { user } = setup(`/analytics/?company=${hex(100)}&location=${hex(3)}`, fakeAnalytics({ options: TWO_COMPANIES }));
    await user.click(await screen.findByRole("button", { name: /^Company:/ }));
    await user.click(screen.getByRole("checkbox", { name: "Bolt" }));
    await user.click(screen.getByRole("checkbox", { name: "Acme" }));
    await user.click(screen.getByRole("button", { name: "Done" }));
    await waitFor(() => expect(screen.getByTestId("where").textContent).toBe(`/analytics/?company=${hex(101)}`));
  });

  it("says when location tags could not be loaded and keeps a chosen tag removable", async () => {
    const { user } = setup(
      `/analytics/?locationTag=${hex(7)}`,
      fakeAnalytics({ options: { locationTags: [], unavailable: ["platform"] } }),
    );
    expect(await screen.findByText("Location tags could not be loaded. Chosen tags still apply.")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "More filters (1)" }));
    await user.click(screen.getByRole("button", { name: /^Location tag:/ }));
    await user.click(screen.getByRole("checkbox", { name: "No longer available" }));
    await user.keyboard("{Escape}");
    await user.click(screen.getByRole("button", { name: "Apply" }));
    await waitFor(() => expect(screen.getByTestId("where").textContent).toBe("/analytics/"));
  });

  it("moves focus to the next chip, then to the field list, when a custom field chip is removed", async () => {
    const { user } = setup(`/analytics/?field=${hex(50)}:East&field=${hex(50)}:West`);
    await user.click(await screen.findByRole("button", { name: "More filters (1)" }));
    await user.click(await screen.findByRole("button", { name: "Remove Region: East" }));
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Remove Region: West" }));
    await user.click(screen.getByRole("button", { name: "Remove Region: West" }));
    expect(document.activeElement).toBe(screen.getByLabelText("Custom field"));
  });

  it("applies a filter when its popover closes, shows it as a chip, and Clear all removes it (AC-018-02)", async () => {
    const { user, fake } = setup("/analytics/", fakeAnalytics({ options: TWO_COMPANIES }));
    expect(screen.queryByRole("button", { name: "Apply" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Reset" })).toBeNull();
    await user.click(await screen.findByRole("button", { name: /^Location:/ }));
    await user.click(screen.getByRole("checkbox", { name: "North" }));
    expect(screen.getByTestId("where").textContent).toBe("/analytics/");
    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.getByTestId("where").textContent).toBe(`/analytics/?location=${hex(3)}`));
    await waitFor(() => expect(fake.calls.some((c) => c.query.get("location") === hex(3))).toBe(true));
    expect(screen.getByRole("button", { name: "Remove filter Location: North" })).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Clear all" }));
    await waitFor(() => expect(screen.getByTestId("where").textContent).toBe("/analytics/"));
  });

  // CodeAnt review, PR #573: a toolbar filter applies only the toolbar's own choices.
  it("leaves unapplied More filters out when a toolbar filter closes", async () => {
    const { user } = setup("/analytics/", fakeAnalytics({ options: { ...TWO_COMPANIES, peopleSeen: [{ id: hex(61), name: "Ana Diaz" }] } }));
    await user.click(await screen.findByRole("button", { name: "More filters" }));
    await user.click(screen.getByRole("button", { name: /^Person seen:/ }));
    await user.click(screen.getByRole("checkbox", { name: "Ana Diaz" }));
    await user.keyboard("{Escape}");
    await user.click(screen.getByRole("button", { name: "Close More filters" }));
    await user.click(screen.getByRole("button", { name: /^Location:/ }));
    await user.click(screen.getByRole("checkbox", { name: "North" }));
    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.getByTestId("where").textContent).toBe(`/analytics/?location=${hex(3)}`));
  });

  it("says so when the dates in the address are the wrong way round", async () => {
    setup("/analytics/?from=2026-12-20&to=2026-12-01");
    expect((await screen.findByRole("alert")).textContent).toMatch(/dates in the address are not valid/);
  });

  it("names the date preset in use and applies another on close", async () => {
    const { user } = setup("/analytics/");
    const date = await screen.findByRole("button", { name: /Audit date: Last 30 days/ });
    await user.click(date);
    await user.click(screen.getByRole("button", { name: "Last 7 days" }));
    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.getByTestId("where").textContent).toMatch(/^\/analytics\/\?from=\d{4}-\d{2}-\d{2}&to=\d{4}-\d{2}-\d{2}$/));
    expect(screen.getByRole("button", { name: /Audit date: Last 7 days/ })).toBeTruthy();
  });

  it("keeps focus inside Customise when a panel is hidden or shown", async () => {
    const { user } = setup("/analytics/");
    await screen.findByRole("heading", { level: 2, name: "Most failed questions" });
    await user.click(screen.getByRole("button", { name: "Customise" }));
    const dialog = await screen.findByRole("dialog", { name: "Customise home" });
    await user.click(within(dialog).getByRole("button", { name: "Hide Start audit button" }));
    expect(dialog.contains(document.activeElement)).toBe(true);
    expect(document.activeElement).toBe(within(dialog).getByRole("button", { name: "Show Start audit button" }));
    await user.click(within(dialog).getByRole("button", { name: "Show Start audit button" }));
    expect(document.activeElement).toBe(within(dialog).getByRole("button", { name: "Hide Start audit button" }));
  });
});
