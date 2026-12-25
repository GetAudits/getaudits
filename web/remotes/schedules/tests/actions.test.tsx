import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it } from "vitest";
import App from "../src/App";
import { ACTIONS, REQUIRED_FEATURES } from "../src/features";
import { expectNoAxeViolations } from "./a11y";
import { BEN, CO_A, fakeSchedules, hex, LONDON, occurrence, SAFETY, schedule } from "./fakeSchedules";

const COMPANIES = [{ id: CO_A, name: "Company A", code: "A" }];
const OWNER = schedule(0, { title: "Morning walks" });

function setup(
  path = "/schedules/",
  features: Record<string, string[]> = REQUIRED_FEATURES,
  rows = [occurrence(1, { title: "Morning walk" }), occurrence(2, { title: "Done walk", status: "completed" })],
  saved = [OWNER, schedule(3, { title: "Old walk", status: "archived" })],
) {
  const fake = fakeSchedules(rows, saved);
  const host = createFakeHost({ features, apiClient: fake.apiClient, companies: COMPANIES }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter initialEntries={[path]}>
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

async function openPanel(user: ReturnType<typeof userEvent.setup>, title = "Morning walk") {
  await user.click(await screen.findByRole("button", { name: `Actions for ${title}` }));
  return screen.findByRole("complementary", { name: title });
}

describe("occurrence actions", () => {
  it("offers only the actions the user holds, and none once started or done", async () => {
    const { user } = setup("/schedules/", { "feat:schedules": [ACTIONS.view] });
    const panel = await openPanel(user);
    for (const name of ["Edit this event", "Edit this and following events", "Reassign", "Skip", "Lock"]) {
      expect(within(panel).queryByRole("button", { name })).toBeNull();
    }
    expect(within(panel).getByRole("link", { name: "View schedule" })).toBeTruthy();
  });

  it("hides changes for a completed occurrence", async () => {
    const { user } = setup();
    const panel = await openPanel(user, "Done walk");
    expect(within(panel).queryByRole("button", { name: "Skip" })).toBeNull();
    expect(within(panel).queryByRole("button", { name: "Edit this event" })).toBeNull();
  });

  it("skips with a required reason", async () => {
    const { fake, user } = setup();
    const panel = await openPanel(user);
    await user.click(within(panel).getByRole("button", { name: "Skip" }));
    const dialog = await screen.findByRole("dialog", { name: "Skip occurrence" });
    await user.click(within(dialog).getByRole("button", { name: "Skip occurrence" }));
    expect(within(dialog).getByText("Enter a reason")).toBeTruthy();
    await user.type(within(dialog).getByRole("textbox", { name: /Reason/ }), "Closed for works");
    await user.click(within(dialog).getByRole("button", { name: "Skip occurrence" }));
    expect(await screen.findByText("Occurrence skipped")).toBeTruthy();
    expect(fake.lastBody("POST", `/api/schedules/occurrences/${hex(1001)}/skip`)).toEqual({ reason: "Closed for works" });
  });

  it("locks and then offers unlock", async () => {
    const { fake, user } = setup();
    const panel = await openPanel(user);
    await user.click(within(panel).getByRole("button", { name: "Lock" }));
    expect(await screen.findByText("Occurrence locked")).toBeTruthy();
    expect(await within(panel).findByRole("button", { name: "Unlock" })).toBeTruthy();
    expect(fake.calls.some((c) => c.method === "POST" && c.path.endsWith("/lock"))).toBe(true);
  });

  it("reassigns to the people picked", async () => {
    const { fake, user } = setup();
    const panel = await openPanel(user);
    await user.click(within(panel).getByRole("button", { name: "Reassign" }));
    const dialog = await screen.findByRole("dialog", { name: "Reassign occurrence" });
    const people = await within(dialog).findByRole("group", { name: "People" });
    await user.click(within(people).getByRole("checkbox", { name: "Dev User" }));
    await user.click(within(people).getByRole("checkbox", { name: "Ben Lead" }));
    await user.click(within(dialog).getByRole("button", { name: "Reassign" }));
    expect(await screen.findByText("Occurrence reassigned")).toBeTruthy();
    expect(fake.lastBody("POST", `/api/schedules/occurrences/${hex(1001)}/reassign`)).toEqual({
      assignees: [{ id: BEN, name: "Ben Lead" }],
    });
  });

  it("edits one occurrence in its location's time zone", async () => {
    const { fake, user } = setup();
    const panel = await openPanel(user);
    await user.click(within(panel).getByRole("button", { name: "Edit this event" }));
    const dialog = await screen.findByRole("dialog", { name: "Edit this event" });
    expect((within(dialog).getByLabelText(/^Date/) as HTMLInputElement).value).toBe("2027-01-11");
    const time = within(dialog).getByRole("textbox", { name: /Start time/ });
    expect((time as HTMLInputElement).value).toBe("09:00");
    await user.clear(time);
    await user.type(time, "10:30");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Occurrence updated")).toBeTruthy();
    expect(fake.lastBody("PUT", `/api/schedules/occurrences/${hex(1001)}`)).toEqual({
      date: "2027-01-11",
      startTime: "10:30",
      durationMinutes: 120,
      checklistId: SAFETY,
      assignees: [{ id: expect.any(String), name: "Dev User" }],
    });
  });

  it("edits this and following events as a new schedule", async () => {
    const { fake, user } = setup();
    const panel = await openPanel(user);
    await user.click(within(panel).getByRole("link", { name: "Edit this and following events" }));
    expect(await screen.findByRole("heading", { name: "Edit this and following events" })).toBeTruthy();
    for (let i = 0; i < 3; i += 1) await user.click(await screen.findByRole("button", { name: "Next" }));
    await screen.findByText(/occurrences in the first 90 days/);
    await user.click(screen.getByRole("button", { name: "Save schedule" }));
    expect(await screen.findByText("Schedule saved")).toBeTruthy();
    const body = fake.lastBody("POST", `/api/schedules/occurrences/${hex(1001)}/split`) as { rule: { start: string } };
    expect(body.rule.start).toBe("2027-01-11");
  });

  it("shows who changed the occurrence", async () => {
    const { user } = setup();
    const panel = await openPanel(user);
    await user.click(within(panel).getByRole("button", { name: "Show activity" }));
    const log = await within(panel).findByRole("list", { name: "Occurrence activity" });
    expect(within(log).getByText(/Locked/)).toBeTruthy();
    expect(within(log).getByText(/Ada Lovelace/)).toBeTruthy();
  });

  it("has no accessibility violations with the panel open", async () => {
    const { user, view } = setup();
    await openPanel(user);
    await expectNoAxeViolations(view.container);
  });
});

describe("view schedule", () => {
  it("shows the schedule and archives it after confirming", async () => {
    const { fake, user } = setup(`/schedules/${OWNER.id}`);
    expect(await screen.findByRole("heading", { name: "Morning walks" })).toBeTruthy();
    expect(screen.getByText("London site", { selector: "dd" })).toBeTruthy();
    expect(screen.getByText("Fire Safety", { selector: "dd" })).toBeTruthy();
    // Its own dates, asked for by schedule (023).
    expect(await screen.findByRole("table", { name: "Dates of this schedule" })).toBeTruthy();
    const dates = fake.calls.find((c) => c.path === "/api/schedules/occurrences")!;
    expect(dates.query.get("scheduleId")).toBe(OWNER.id);
    expect(screen.getByRole("link", { name: "Edit" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Clone" })).toBeTruthy();
    const log = await screen.findByRole("list", { name: "Schedule activity" });
    expect(within(log).getByText(/Created/)).toBeTruthy();
    expect(within(log).getByText(/Ada Lovelace/)).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Archive" }));
    const dialog = await screen.findByRole("dialog", { name: "Archive schedule" });
    await user.click(within(dialog).getByRole("button", { name: "Archive schedule" }));
    expect(await screen.findByText("Schedule archived")).toBeTruthy();
    expect(fake.calls.some((c) => c.method === "POST" && c.path === `/api/schedules/schedules/${OWNER.id}/archive`)).toBe(true);
    expect(await screen.findByRole("button", { name: "Restore" })).toBeTruthy();
  });

  it("hides edit and archive without the actions", async () => {
    setup(`/schedules/${OWNER.id}`, { "feat:schedules": [ACTIONS.view] });
    await screen.findByRole("heading", { name: "Morning walks" });
    expect(screen.queryByRole("link", { name: "Edit" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Archive" })).toBeNull();
  });

  it("restores from the archived list", async () => {
    const { fake, user } = setup("/schedules/archived");
    await user.click(await screen.findByRole("button", { name: "Restore Old walk" }));
    expect(await screen.findByText("Schedule restored")).toBeTruthy();
    await waitFor(() =>
      expect(fake.calls.some((c) => c.method === "POST" && c.path === `/api/schedules/schedules/${hex(503)}/restore`)).toBe(true),
    );
    expect(LONDON).toBeTruthy();
  });
});
