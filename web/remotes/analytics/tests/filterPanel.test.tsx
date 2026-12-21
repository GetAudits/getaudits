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
    await user.click(await screen.findByText("Checklist:", { exact: false }));
    await user.type(screen.getByRole("searchbox", { name: "Search checklist" }), "zzz");
    expect((screen.getByRole("checkbox", { name: "Kitchen" }) as HTMLInputElement).checked).toBe(true);
    const gone = screen.getByRole("checkbox", { name: "No longer available" }) as HTMLInputElement;
    expect(gone.checked).toBe(true);
    await user.click(gone);
    await user.click(screen.getByRole("button", { name: "Apply" }));
    await waitFor(() => expect(screen.getByTestId("where").textContent).toBe(`/analytics/?checklist=${hex(2)}`));
  });

  it("filters by person seen when people are recorded, and hides the filter otherwise (009 FR-009-26)", async () => {
    const { user, fake } = setup("/analytics/", fakeAnalytics({ options: { peopleSeen: [{ id: hex(61), name: "Ana Diaz" }] } }));
    await user.click(await screen.findByText("Person seen:", { exact: false }));
    await user.click(screen.getByRole("checkbox", { name: "Ana Diaz" }));
    await user.click(screen.getByRole("button", { name: "Apply" }));
    await waitFor(() => expect(screen.getByTestId("where").textContent).toBe(`/analytics/?personSeen=${hex(61)}`));
    await waitFor(() => expect(fake.calls.some((c) => c.query.get("personSeen") === hex(61))).toBe(true));
  });

  it("shows no person seen filter when nobody is recorded", async () => {
    setup("/analytics/");
    await screen.findByText("Checklist:", { exact: false });
    expect(screen.queryByText("Person seen:", { exact: false })).toBeNull();
  });

  it("drops chosen locations of companies no longer chosen", async () => {
    const { user } = setup(`/analytics/?company=${hex(100)}&location=${hex(3)}`, fakeAnalytics({ options: TWO_COMPANIES }));
    await user.click(await screen.findByText("Company:", { exact: false }));
    await user.click(screen.getByRole("checkbox", { name: "Bolt" }));
    await user.click(screen.getByRole("checkbox", { name: "Acme" }));
    await user.click(screen.getByRole("button", { name: "Apply" }));
    await waitFor(() => expect(screen.getByTestId("where").textContent).toBe(`/analytics/?company=${hex(101)}`));
  });

  it("says when location tags could not be loaded and keeps a chosen tag removable", async () => {
    const { user } = setup(
      `/analytics/?locationTag=${hex(7)}`,
      fakeAnalytics({ options: { locationTags: [], unavailable: ["platform"] } }),
    );
    expect(await screen.findByText("Location tags could not be loaded. Chosen tags still apply.")).toBeTruthy();
    await user.click(screen.getByText("Location tag:", { exact: false }));
    await user.click(screen.getByRole("checkbox", { name: "No longer available" }));
    await user.click(screen.getByRole("button", { name: "Apply" }));
    await waitFor(() => expect(screen.getByTestId("where").textContent).toBe("/analytics/"));
  });

  it("moves focus to the next chip, then to the field list, when a custom field chip is removed", async () => {
    const { user } = setup(`/analytics/?field=${hex(50)}:East&field=${hex(50)}:West`);
    await user.click(await screen.findByRole("button", { name: "Remove Region: East" }));
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Remove Region: West" }));
    await user.click(screen.getByRole("button", { name: "Remove Region: West" }));
    expect(document.activeElement).toBe(screen.getByLabelText("Custom field"));
  });

  it("keeps focus inside Customise when a panel is hidden or shown", async () => {
    const { user } = setup("/analytics/");
    await screen.findByRole("heading", { level: 2, name: "Top failures" });
    await user.click(screen.getByRole("button", { name: "Customise" }));
    const dialog = await screen.findByRole("dialog", { name: "Customise home" });
    await user.click(within(dialog).getByRole("button", { name: "Hide Start audit" }));
    expect(dialog.contains(document.activeElement)).toBe(true);
    expect(document.activeElement).toBe(within(dialog).getByRole("button", { name: "Show Start audit" }));
    await user.click(within(dialog).getByRole("button", { name: "Show Start audit" }));
    expect(document.activeElement).toBe(within(dialog).getByRole("button", { name: "Hide Start audit" }));
  });
});
