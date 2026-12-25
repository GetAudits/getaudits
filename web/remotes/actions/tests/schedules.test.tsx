import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider, type ApiClient } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it } from "vitest";
import App from "../src/App";
import { SCHEDULES } from "../src/features";
import { fromSchedule, scheduleProblems, toScheduleIn } from "../src/schedules/scheduleModel";
import { monthOf, shiftMonth, today } from "../src/schedules/schedulesApi";
// Compile the lazy screen when the file loads, not inside a test's wait (cold parallel runs).
import "../src/schedules/SchedulesPage";
import { expectNoAxeViolations } from "./a11y";
import { CO_A, GRACE, hex, json, KOLKATA, LONDON, ME, problem, type Call } from "./fakeActions";

const CONFIG_ID = hex(81);

const SCHEDULE = {
  id: hex(301),
  title: "Weekly fire door check",
  description: "",
  configurationId: CONFIG_ID,
  configurationName: "Tasks",
  actionType: "Task",
  companyId: CO_A,
  companyName: "Company A",
  locationId: LONDON,
  locationName: "London site",
  timeZone: "Europe/London",
  assignees: [{ id: GRACE, name: "Grace Hopper" }],
  priorityId: "high",
  priorityLabel: "High",
  frequency: "weekly",
  weekdays: [1],
  monthDay: null,
  startDate: "2027-01-06",
  endDate: null,
  leadDays: 0,
  pattern: "Weekly on Mon",
  nextDue: "2027-01-11",
  status: "active",
  raisedCount: 2,
  lastRaisedFor: "2027-01-04",
  createdByName: "Dev User",
  createdAt: "2027-01-01T00:00:00Z",
  updatedAt: "2027-01-01T00:00:00Z",
};

const CONFIGURATIONS = [
  {
    id: CONFIG_ID,
    name: "Tasks",
    actionType: "Task",
    priorities: [
      { id: "high", label: "High", isDefault: false },
      { id: "medium", label: "Medium", isDefault: true },
    ],
  },
];

const PICKS = {
  locations: [
    { id: LONDON, name: "London site", code: "LDN", timeZone: "Europe/London", companyId: CO_A, companyName: "Company A", tags: [] },
    { id: KOLKATA, name: "Kolkata site", code: "", timeZone: "Asia/Kolkata", companyId: CO_A, companyName: "Company A", tags: [] },
  ],
  users: [
    { id: ME, name: "Dev User", email: null, tags: [] },
    { id: GRACE, name: "Grace Hopper", email: "grace@example.com", tags: [] },
  ],
};

const SUMMARY = {
  active: 1,
  archived: 1,
  daily: 0,
  weekly: 1,
  monthly: 0,
  dueNext7Days: 1,
  raisedLast30Days: 2,
  openFromSchedules: 1,
  overdueFromSchedules: 0,
};

type Row = Omit<typeof SCHEDULE, "nextDue"> & { nextDue: string | null } & Record<string, unknown>;

function fakeSchedules(options: { refuse?: { code: string; field: string } } = {}) {
  const rows: Row[] = [structuredClone(SCHEDULE), { ...structuredClone(SCHEDULE), id: hex(302), title: "Old walk", status: "archived", nextDue: null }];
  const calls: Call[] = [];
  const base = "/api/actions/action-schedules";

  function handle({ method, path, query, body }: Call): Response {
    if (method === "GET" && path === "/api/platform/action-schedule-picks") return json(200, PICKS);
    if (method === "GET" && path === `${base}/configurations`) return json(200, CONFIGURATIONS);
    if (method === "GET" && path === `${base}/summary`) return json(200, SUMMARY);
    if (method === "GET" && path === `${base}/calendar`) {
      return json(200, {
        fromDate: query.get("from"),
        toDate: query.get("to"),
        items: [
          { scheduleId: SCHEDULE.id, title: SCHEDULE.title, locationName: "London site", dueDate: "2027-01-04", actionId: hex(901), actionNumber: "ACT-12", actionStatus: "open", skipped: null },
          { scheduleId: SCHEDULE.id, title: SCHEDULE.title, locationName: "London site", dueDate: "2027-01-11", actionId: null, actionNumber: null, actionStatus: null, skipped: "configuration_archived" },
          { scheduleId: SCHEDULE.id, title: SCHEDULE.title, locationName: "London site", dueDate: "2027-01-18", actionId: null, actionNumber: null, actionStatus: null, skipped: null },
        ],
      });
    }
    if (method === "GET" && path === base) {
      const status = query.get("status") ?? "active";
      const search = (query.get("search") ?? "").toLowerCase();
      const frequency = query.get("frequency");
      const items = rows.filter((r) => r.status === status && (!frequency || r.frequency === frequency) && (!search || r.title.toLowerCase().includes(search)));
      return json(200, { items, total: items.length, totalPages: 1, page: 1, size: 25 });
    }
    if ((method === "POST" && path === base) || method === "PUT") {
      if (options.refuse) return problem(422, options.refuse.code, "This location is not active in this tenant", { field: options.refuse.field });
      const id = method === "PUT" ? path.split("/").pop()! : hex(303);
      const saved = { ...structuredClone(SCHEDULE), ...body, id, pattern: "Weekly on Mon", status: "active" } as Row;
      const at = rows.findIndex((r) => r.id === id);
      if (at >= 0) rows[at] = saved;
      else rows.push(saved);
      return json(method === "PUT" ? 200 : 201, saved);
    }
    const move = path.match(/\/action-schedules\/([0-9a-f]{32})\/(archive|restore)$/);
    if (method === "POST" && move) {
      const row = rows.find((r) => r.id === move[1])!;
      row.status = move[2] === "archive" ? "archived" : "active";
      return json(200, row);
    }
    return problem(404, "not_found", `No fake for ${method} ${path}`);
  }

  const apiClient: ApiClient = {
    async fetch(path, init = {}) {
      const url = new URL(path, "http://fake.invalid");
      const method = (init.method ?? "GET").toUpperCase();
      const body = typeof init.body === "string" ? (JSON.parse(init.body) as Record<string, unknown>) : {};
      const call = { method, path: url.pathname, query: url.searchParams, body };
      calls.push(call);
      return handle(call);
    },
  };
  return { apiClient, rows, calls };
}

const ALL = { "feat:action_schedules": Object.values(SCHEDULES) };
const VIEW_ONLY = { "feat:action_schedules": [SCHEDULES.view] };

function renderAt(features: Record<string, string[]> = ALL, options: Parameters<typeof fakeSchedules>[0] = {}) {
  const fake = fakeSchedules(options);
  const host = createFakeHost({ features, apiClient: fake.apiClient }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter initialEntries={["/actions/schedules"]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Routes>
            <Route path="/actions/*" element={<App />} />
          </Routes>
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { fake, user, view };
}

async function scheduleRow(title = "Weekly fire door check") {
  const table = await screen.findByRole("table", { name: /action schedules/i });
  await within(table).findByText(title);
  return within(table).getByText(title).closest("tr")!;
}

describe("action schedules", () => {
  it("lists schedules with their pattern, next due date, assignees and what they raised", async () => {
    renderAt();
    expect(await screen.findByRole("heading", { name: "Action schedules", level: 1 })).toBeTruthy();
    const row = await scheduleRow();
    expect(row.textContent).toContain("London site");
    expect(row.textContent).toContain("Weekly on Mon");
    expect(row.textContent).toContain("Grace Hopper");
    expect(row.textContent).toContain("High");
    expect(row.textContent).toMatch(/^.*2, last for/);
    expect(screen.queryByText("Old walk")).toBeNull();
  });

  it("archives a schedule after confirming, and restores it from Archived", async () => {
    const { user, fake } = renderAt();
    await scheduleRow();
    await user.click(await screen.findByRole("button", { name: "Actions for Weekly fire door check" }));
    await user.click(screen.getByRole("button", { name: "Archive Weekly fire door check" }));
    const confirm = await screen.findByRole("dialog", { name: /Archive Weekly fire door check/ });
    expect(confirm.textContent).toContain("Actions already raised stay");
    await user.click(within(confirm).getByRole("button", { name: "Archive" }));
    await screen.findByText("Weekly fire door check archived");
    await user.click(screen.getByRole("tab", { name: "Archived" }));
    await scheduleRow("Old walk");
    await user.click(await screen.findByRole("button", { name: "Restore Weekly fire door check" }));
    await user.click(within(await screen.findByRole("dialog", { name: /Restore/ })).getByRole("button", { name: "Restore" }));
    await waitFor(() => expect(fake.rows[0]!.status).toBe("active"));
  });

  it("adds a weekly schedule: checks the pattern first, then sends every field", async () => {
    const { user, fake } = renderAt();
    await user.click(await screen.findByRole("button", { name: "Add task schedule" }));
    const dialog = await screen.findByRole("dialog", { name: "Add task schedule" });
    await user.click(within(dialog).getByRole("checkbox", { name: "Monday" }));
    await user.click(within(dialog).getByRole("button", { name: "Add schedule" }));
    expect(within(dialog).getAllByText("Enter a title.").length).toBeGreaterThan(0);
    expect(within(dialog).getAllByText("Choose a location.").length).toBeGreaterThan(0);
    expect(within(dialog).getAllByText("Choose at least one day of the week.").length).toBeGreaterThan(0);
    expect(fake.calls.some((c) => c.method === "POST")).toBe(false);

    await user.type(within(dialog).getByLabelText(/^Title/), "Monday walk");
    await user.selectOptions(within(dialog).getByLabelText(/^Location/), LONDON);
    await user.click(within(dialog).getByRole("checkbox", { name: "Monday" }));
    await user.click(within(dialog).getByRole("checkbox", { name: "Thursday" }));
    await user.selectOptions(within(dialog).getByLabelText(/^Priority/), "high");
    await user.click(within(dialog).getByRole("checkbox", { name: /Grace Hopper/ }));
    await user.clear(within(dialog).getByLabelText(/days before it is due/));
    await user.type(within(dialog).getByLabelText(/days before it is due/), "2");
    await user.click(within(dialog).getByRole("button", { name: "Add schedule" }));
    await screen.findByText("Monday walk added");
    const sent = fake.calls.find((c) => c.method === "POST" && c.path === "/api/actions/action-schedules")!.body;
    expect(sent).toEqual({
      title: "Monday walk",
      description: "",
      configurationId: CONFIG_ID,
      locationId: LONDON,
      assigneeIds: [GRACE],
      priorityId: "high",
      frequency: "weekly",
      weekdays: [1, 4],
      monthDay: null,
      startDate: today(),
      endDate: null,
      leadDays: 2,
    });
  });

  it("shows a refusal from the service on the field it names", async () => {
    const { user } = renderAt(ALL, { refuse: { code: "unknown_location", field: "locationId" } });
    await user.click(await screen.findByRole("button", { name: "Actions for Weekly fire door check" }));
    await user.click(await screen.findByRole("button", { name: "Change Weekly fire door check" }));
    const dialog = await screen.findByRole("dialog", { name: "Change Weekly fire door check" });
    expect((within(dialog).getByLabelText(/^Title/) as HTMLInputElement).value).toBe("Weekly fire door check");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    const location = within(dialog).getByLabelText(/^Location/);
    await waitFor(() => expect(location.getAttribute("aria-invalid")).toBe("true"));
    expect(within(dialog).getAllByText("This location is not active in this tenant").length).toBeGreaterThan(0);
  });

  it("asks only for the day of the month on a monthly schedule", async () => {
    const { user } = renderAt();
    await user.click(await screen.findByRole("button", { name: "Add task schedule" }));
    const dialog = await screen.findByRole("dialog", { name: "Add task schedule" });
    await user.selectOptions(within(dialog).getByLabelText("Frequency"), "monthly");
    expect(within(dialog).queryByRole("checkbox", { name: "Monday" })).toBeNull();
    expect(within(dialog).getByLabelText(/Day of the month/)).toBeTruthy();
    expect(within(dialog).getByText("In a shorter month, the last day is used.")).toBeTruthy();
  });

  it("shows the calendar: raised actions link to them, skipped and coming dates say so", async () => {
    const { user, fake } = renderAt();
    await user.click(await screen.findByRole("tab", { name: "Calendar" }));
    const table = await screen.findByRole("table", { name: /Due dates in/ });
    await within(table).findByRole("link", { name: "ACT-12 (open)" });
    expect(within(table).getByRole("link", { name: "ACT-12 (open)" }).getAttribute("href")).toBe(`/actions/${hex(901)}`);
    expect(within(table).getByText("Not raised: its configuration was archived")).toBeTruthy();
    expect(within(table).getByText("To be raised")).toBeTruthy();
    const month = monthOf(today());
    const first = fake.calls.find((c) => c.path.endsWith("/calendar"))!;
    expect([first.query.get("from"), first.query.get("to")]).toEqual([month.from, month.to]);
    await user.click(screen.getByRole("button", { name: "Next month" }));
    const next = monthOf(shiftMonth(month.from, 1));
    await waitFor(() => expect(fake.calls.filter((c) => c.path.endsWith("/calendar")).pop()!.query.get("from")).toBe(next.from));
  });

  it("shows the summary counts", async () => {
    const { user } = renderAt();
    await user.click(await screen.findByRole("tab", { name: "Summary" }));
    const summary = await screen.findByLabelText("Action schedules summary");
    expect(within(summary).getByText("Actions raised in the last 30 days").nextElementSibling!.textContent).toBe("2");
    expect(within(summary).getByText("Due in the next 7 days").nextElementSibling!.textContent).toBe("1");
  });

  it("offers no add, change or archive with view access only", async () => {
    renderAt(VIEW_ONLY);
    await scheduleRow();
    expect(screen.queryByRole("button", { name: "Add task schedule" })).toBeNull();
    expect(screen.queryByRole("button", { name: /^Change / })).toBeNull();
    expect(screen.queryByRole("button", { name: /^Archive / })).toBeNull();
  });

  it("has no accessibility violations on the list and in the editor", async () => {
    const { user, view } = renderAt();
    await scheduleRow();
    await expectNoAxeViolations(view.container);
    await user.click(screen.getByRole("button", { name: "Add task schedule" }));
    const dialog = await screen.findByRole("dialog", { name: "Add task schedule" });
    await expectNoAxeViolations(dialog);
  });
});

describe("schedule model", () => {
  it("sends only the pattern fields its frequency uses", () => {
    const draft = { ...fromSchedule(SCHEDULE as never), frequency: "monthly" as const, monthDay: "31" };
    expect(toScheduleIn(draft)).toMatchObject({ frequency: "monthly", weekdays: [], monthDay: 31 });
    expect(toScheduleIn({ ...draft, frequency: "daily" })).toMatchObject({ weekdays: [], monthDay: null });
  });

  it("checks dates, lead days and the day of the month as the service does", () => {
    const draft = fromSchedule(SCHEDULE as never);
    expect(scheduleProblems({ ...draft, endDate: "2027-01-01" }).endDate).toBeTruthy();
    expect(scheduleProblems({ ...draft, leadDays: "31" }).leadDays).toBeTruthy();
    expect(scheduleProblems({ ...draft, frequency: "monthly", monthDay: "32" }).monthDay).toBeTruthy();
    expect(scheduleProblems(draft)).toEqual({});
  });

  it("finds a month's first and last day and the months around it", () => {
    expect(monthOf("2028-02-14")).toEqual({ from: "2028-02-01", to: "2028-02-29" });
    expect(shiftMonth("2027-12-01", 1)).toBe("2028-01-01");
    expect(shiftMonth("2027-01-01", -1)).toBe("2026-12-01");
  });
});
