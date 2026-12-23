import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it } from "vitest";
import App from "../src/App";
import { REQUIRED_FEATURES } from "../src/features";
import { defaultRange, frequencyText, localParts } from "../src/occurrences/occurrencesApi";
import { OccurrencesPage } from "../src/occurrences/OccurrencesPage";
import { expectNoAxeViolations } from "./a11y";
import { DEPT, fakeSchedules, KOLKATA, LONDON, occurrence, problem, schedule } from "./fakeSchedules";

function setup(features: Record<string, string[]> = REQUIRED_FEATURES, rows = SAMPLE) {
  const fake = fakeSchedules(rows);
  const host = createFakeHost({ features, apiClient: fake.apiClient }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter>
      <HostProvider value={host}>
        <ToastProvider>
          <OccurrencesPage />
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { fake, user, view };
}

const SAMPLE = [
  occurrence(1, { title: "Morning walk" }),
  occurrence(2, {
    title: "Kolkata check",
    locationId: KOLKATA,
    locationName: "Kolkata site",
    timeZone: "Asia/Kolkata",
    startsAt: "2027-01-11T03:30:00Z",
    endsAt: "2027-01-11T05:30:00Z",
    status: "missed",
  }),
  occurrence(3, { title: "Skipped walk", status: "skipped", skipReason: "Site closed", assignees: [], mode: "each" }),
];

describe("occurrence list", () => {
  it("shows the recorded columns with local dates and times", async () => {
    setup();
    const table = await screen.findByRole("table", { name: "Schedule occurrences" });
    const headers = within(table).getAllByRole("columnheader").map((h) => h.textContent?.replace(/[^A-Za-z ]/g, "").trim());
    expect(headers.slice(0, 10)).toEqual([
      "Date",
      "Timeframe",
      "Company",
      "Title",
      "Location",
      "Frequency",
      "Checklist",
      "Assignees",
      "Status",
      "Started",
    ]);
    const kolkata = within(table).getByRole("row", { name: /Kolkata check/ });
    expect(within(kolkata).getByText("09:00 to 11:00")).toBeTruthy();
    expect(within(kolkata).getByText("Missed")).toBeTruthy();
    expect(within(kolkata).getByText("Dev User (any)")).toBeTruthy();
    const skipped = within(table).getByRole("row", { name: /Skipped walk/ });
    expect(within(skipped).getByText("Skipped: Site closed")).toBeTruthy();
  });

  it("filters by status tab and shows counts for every tab", async () => {
    const { user, fake } = setup();
    const tabs = await screen.findByRole("group", { name: "Status" });
    await waitFor(() => expect(within(tabs).getByRole("button", { name: "Missed (1)" })).toBeTruthy());
    expect(within(tabs).getByRole("button", { name: "All (3)" }).getAttribute("aria-pressed")).toBe("true");
    await user.click(within(tabs).getByRole("button", { name: "Missed (1)" }));
    await waitFor(() => expect(fake.lastList().getAll("status")).toEqual(["missed"]));
    const table = screen.getByRole("table", { name: "Schedule occurrences" });
    await waitFor(() => expect(within(table).queryByText("Morning walk")).toBeNull());
    expect(within(tabs).getByRole("button", { name: "To do (1)" })).toBeTruthy();
    expect(screen.getByText(/About due soon/)).toBeTruthy();
  });

  it("sends the default 14 day range and each filter to the server", async () => {
    const { user, fake } = setup();
    await screen.findByRole("table", { name: "Schedule occurrences" });
    const range = defaultRange();
    expect(fake.lastList().get("from")).toBe(range.from);
    expect(fake.lastList().get("to")).toBe(range.to);
    await user.click(await screen.findByRole("button", { name: /^Location(:|$)/, expanded: false }));
    const location = screen.getByRole("combobox", { name: "Location" });
    await waitFor(() => expect(within(location).getByRole("option", { name: "London site" })).toBeTruthy());
    await user.selectOptions(location, LONDON);
    await waitFor(() => expect(fake.lastList().get("locationId")).toBe(LONDON));
    await user.click(await screen.findByRole("button", { name: /^Department(:|$)/, expanded: false }));
    await user.selectOptions(screen.getByRole("combobox", { name: "Department" }), DEPT);
    await waitFor(() => expect(fake.lastList().get("departmentId")).toBe(DEPT));
    expect(within(screen.getByRole("combobox", { name: "Department" })).getByRole("option", { name: "Kitchen" })).toBeTruthy();
    await user.click(await screen.findByRole("button", { name: /^Started(:|$)/, expanded: false }));
    await user.selectOptions(screen.getByRole("combobox", { name: "Started" }), "no");
    await waitFor(() => expect(fake.lastList().get("started")).toBe("no"));
    await user.type(screen.getByLabelText("Search title, location, checklist or assignee"), "walk{Enter}");
    await waitFor(() => expect(fake.lastList().get("search")).toBe("walk"));
    await user.click(screen.getByRole("button", { name: /Clear filters/ }));
    await waitFor(() => expect(fake.lastList().get("locationId")).toBeNull());
    expect(fake.lastList().get("search")).toBeNull();
  });

  it("sorts on the server and hides columns", async () => {
    const { user, fake } = setup();
    const table = await screen.findByRole("table", { name: "Schedule occurrences" });
    await user.click(within(table).getByRole("button", { name: /Title/ }));
    await waitFor(() => expect(fake.lastList().get("sort")).toBe("title"));
    await user.click(screen.getByRole("button", { name: "Columns" }));
    await user.click(screen.getByRole("checkbox", { name: "Company" }));
    await waitFor(() =>
      expect(within(table).queryByRole("columnheader", { name: /Company/ })).toBeNull(),
    );
  });

  it("shows an error with a retry", async () => {
    const fake = fakeSchedules(SAMPLE);
    fake.failNext("GET", "/api/schedules/occurrences", () => problem(500, "internal_error", "boom"));
    const host = createFakeHost({ features: REQUIRED_FEATURES, apiClient: fake.apiClient }).host();
    render(
      <MemoryRouter>
        <HostProvider value={host}>
          <OccurrencesPage />
        </HostProvider>
      </MemoryRouter>,
    );
    expect(await screen.findByText("Could not load schedules")).toBeTruthy();
    await userEvent.setup().click(screen.getByRole("button", { name: /Try again/ }));
    expect(await screen.findByRole("table", { name: "Schedule occurrences" })).toBeTruthy();
  });

  it("has no accessibility violations", async () => {
    const { view } = setup();
    await screen.findByText("Morning walk");
    await expectNoAxeViolations(view.container);
  });
});

describe("app", () => {
  it("lists archived schedules on their own screen", async () => {
    const fake = fakeSchedules(SAMPLE, [
      schedule(1, { title: "Old walk", status: "archived" }),
      schedule(2, { title: "Live walk" }),
    ]);
    const host = createFakeHost({ features: REQUIRED_FEATURES, apiClient: fake.apiClient }).host();
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/schedules/"]}>
        <HostProvider value={host}>
          <ToastProvider>
            <Routes>
              <Route path="/schedules/*" element={<App />} />
            </Routes>
          </ToastProvider>
        </HostProvider>
      </MemoryRouter>,
    );
    await user.click(await screen.findByRole("link", { name: "Archived schedules" }));
    const table = await screen.findByRole("table", { name: "Archived schedules" });
    expect(await within(table).findByText("Old walk")).toBeTruthy();
    expect(within(table).queryByText("Live walk")).toBeNull();
    expect(within(table).getByText("London site")).toBeTruthy();
  });

  it("refuses without view access", () => {
    const host = createFakeHost({ features: { "feat:schedules": [] } }).host();
    render(
      <MemoryRouter initialEntries={["/"]}>
        <HostProvider value={host}>
          <App />
        </HostProvider>
      </MemoryRouter>,
    );
    expect(screen.getByText("No access to schedules")).toBeTruthy();
  });
});

describe("formatting", () => {
  it("formats frequency and local times", () => {
    expect(frequencyText("weekly", 1)).toBe("Weekly");
    expect(frequencyText("weekly", 2)).toBe("Every 2 weeks");
    expect(localParts("2027-07-01T08:00:00Z", "Europe/London").time).toBe("09:00");
    expect(localParts("2027-01-11T03:30:00Z", "Asia/Kolkata").date).toBe("Mon 11 Jan 2027");
  });
});
