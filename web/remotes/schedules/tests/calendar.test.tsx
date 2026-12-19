import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it } from "vitest";
import App from "../src/App";
import { addMonths, byLocalDate, monthGrid, weekGrid } from "../src/calendar/calendarModel";
import { REQUIRED_FEATURES } from "../src/features";
import { expectNoAxeViolations } from "./a11y";
import { CO_A, fakeSchedules, KOLKATA, occurrence, schedule } from "./fakeSchedules";

const ROWS = [
  occurrence(1, { title: "Morning walk" }),
  occurrence(2, {
    title: "Kolkata check",
    locationId: KOLKATA,
    locationName: "Kolkata site",
    timeZone: "Asia/Kolkata",
    // 03:30 UTC on the 11th is 09:00 on the 11th in Kolkata.
    startsAt: "2027-01-11T03:30:00Z",
    endsAt: "2027-01-11T05:30:00Z",
    status: "missed",
  }),
  occurrence(3, { title: "Late walk", startsAt: "2027-01-20T23:30:00Z", endsAt: "2027-01-21T01:00:00Z", timeZone: "Asia/Kolkata", status: "completed" }),
];

function setup() {
  const fake = fakeSchedules(ROWS, [schedule(0)]);
  const host = createFakeHost({
    features: REQUIRED_FEATURES,
    apiClient: fake.apiClient,
    companies: [{ id: CO_A, name: "Company A", code: "A" }],
  }).host();
  const user = userEvent.setup();
  const view = render(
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
  return { fake, user, view };
}

async function openView(user: ReturnType<typeof userEvent.setup>, name: "Calendar" | "Summary") {
  fireEvent.change(await screen.findByLabelText("From"), { target: { value: "2027-01-05" } });
  fireEvent.change(screen.getByLabelText("To"), { target: { value: "2027-01-31" } });
  await user.click(within(screen.getByRole("group", { name: "View" })).getByRole("button", { name }));
}

describe("calendar model", () => {
  it("covers six weeks from the Monday before the month starts", () => {
    const days = monthGrid("2027-01-20");
    expect(days).toHaveLength(42);
    expect(days[0]).toBe("2026-12-28");
    expect(days[41]).toBe("2027-02-07");
    expect(weekGrid("2027-01-13")).toEqual(["2027-01-11", "2027-01-12", "2027-01-13", "2027-01-14", "2027-01-15", "2027-01-16", "2027-01-17"]);
  });

  it("moves months without running past the month's end", () => {
    expect(addMonths("2027-01-31", 1)).toBe("2027-02-28");
    expect(addMonths("2027-03-15", -3)).toBe("2026-12-15");
  });

  it("places items on the day they start in their location", () => {
    const map = byLocalDate([
      { id: "a", scheduleId: "s", title: "Late", locationName: "K", checklistName: "C", timeZone: "Asia/Kolkata", startsAt: "2027-01-20T23:30:00Z", endsAt: "2027-01-21T01:00:00Z", status: "to_do" },
    ]);
    expect([...map.keys()]).toEqual(["2027-01-21"]);
    expect(map.get("2027-01-21")![0]!.time).toBe("05:00");
  });
});

describe("calendar view", () => {
  it("shows the month's occurrences by local day with their status", async () => {
    const { fake, user } = setup();
    await openView(user, "Calendar");
    const grid = await screen.findByRole("grid", { name: "January 2027" });
    const day11 = await within(grid).findByRole("gridcell", { name: /Monday, 11 January 2027, 2 occurrences/ });
    expect(await within(day11).findByRole("button", { name: /09:00 Kolkata check, Kolkata site, Missed/ })).toBeTruthy();
    expect(within(day11).getByRole("button", { name: /09:00 Morning walk, London site, To do/ })).toBeTruthy();
    const day21 = within(grid).getByRole("gridcell", { name: /Thursday, 21 January 2027, 1 occurrence$/ });
    expect(within(day21).getByRole("button", { name: /05:00 Late walk/ })).toBeTruthy();
    const q = fake.lastQuery("/api/schedules/occurrences/calendar");
    expect([q.get("from"), q.get("to")]).toEqual(["2026-12-28", "2027-02-07"]);
  });

  it("moves between days with the keyboard", async () => {
    const { user } = setup();
    await openView(user, "Calendar");
    const grid = await screen.findByRole("grid", { name: "January 2027" });
    const start = within(grid).getByRole("gridcell", { name: /Tuesday, 5 January 2027/ });
    expect(start.tabIndex).toBe(0);
    start.focus();
    await user.keyboard("{ArrowRight}");
    expect(document.activeElement?.getAttribute("aria-label")).toMatch(/^Wednesday, 6 January 2027/);
    await user.keyboard("{ArrowDown}");
    expect(document.activeElement?.getAttribute("aria-label")).toMatch(/^Wednesday, 13 January 2027/);
    await user.keyboard("{End}");
    expect(document.activeElement?.getAttribute("aria-label")).toMatch(/^Sunday, 17 January 2027/);
    await user.keyboard("{PageDown}");
    expect(await screen.findByRole("grid", { name: "February 2027" })).toBeTruthy();
    expect(document.activeElement?.getAttribute("aria-label")).toMatch(/^Wednesday, 17 February 2027/);
  });

  it("switches to a week and opens an occurrence", async () => {
    const { user } = setup();
    await openView(user, "Calendar");
    await screen.findByRole("grid", { name: "January 2027" });
    await user.click(within(screen.getByRole("group", { name: "Calendar view" })).getByRole("button", { name: "Week" }));
    const grid = await screen.findByRole("grid", { name: "Week of Monday, 4 January 2027" });
    expect(within(grid).getAllByRole("gridcell")).toHaveLength(7);
    await user.click(screen.getByRole("button", { name: "Next week" }));
    const next = await screen.findByRole("grid", { name: "Week of Monday, 11 January 2027" });
    await user.click(await within(next).findByRole("button", { name: /Morning walk/ }));
    expect(await screen.findByRole("complementary", { name: "Morning walk" })).toBeTruthy();
  });

  it("says when the calendar is cut short", async () => {
    const { fake, user } = setup();
    fake.setCalendarTruncated(true);
    await openView(user, "Calendar");
    expect(await screen.findByText(/Narrow the filters to see the rest/)).toBeTruthy();
  });

  it("has no accessibility violations", async () => {
    const { user, view } = setup();
    await openView(user, "Calendar");
    await screen.findByRole("button", { name: /Morning walk/ });
    await expectNoAxeViolations(view.container);
  });
});

describe("summary view", () => {
  it("counts by status per location, then per assignee", async () => {
    const { fake, user } = setup();
    await openView(user, "Summary");
    const table = await screen.findByRole("table", { name: "Summary by location" });
    const kolkata = within(table).getByRole("row", { name: /Kolkata site/ });
    expect(within(kolkata).getAllByRole("cell").map((c) => c.textContent)).toEqual(["0", "0", "0", "1", "0", "0", "1"]);
    const all = within(table).getByRole("row", { name: /^All/ });
    expect(within(all).getAllByRole("cell").at(-1)?.textContent).toBe("3");
    expect(fake.lastQuery("/api/schedules/occurrences/summary").get("from")).toBe("2027-01-05");
    await user.selectOptions(screen.getByRole("combobox", { name: /Group by/ }), "assignee");
    expect(await screen.findByRole("table", { name: "Summary by assignee" })).toBeTruthy();
    expect(fake.lastQuery("/api/schedules/occurrences/summary").get("groupBy")).toBe("assignee");
  });

  it("has no accessibility violations", async () => {
    const { user, view } = setup();
    await openView(user, "Summary");
    await screen.findByRole("table", { name: "Summary by location" });
    await expectNoAxeViolations(view.container);
  });
});
