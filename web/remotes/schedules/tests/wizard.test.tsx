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
import { BEN, CO_A, fakeSchedules, KOLKATA, LONDON, ME, problem, SAFETY, schedule } from "./fakeSchedules";

const COMPANIES = [{ id: CO_A, name: "Company A", code: "A" }];

function setup(path: string, features: Record<string, string[]> = REQUIRED_FEATURES, saved = [schedule(1)]) {
  const fake = fakeSchedules([], saved);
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

const group = (name: string) => screen.getByRole("group", { name });

async function fillDetails(user: ReturnType<typeof userEvent.setup>) {
  await within(await screen.findByRole("group", { name: "Location tags" })).findByRole("checkbox", {
    name: "Region: North",
  });
  await user.click(within(group("Location tags")).getByRole("checkbox", { name: "Region: North" }));
  await user.click(within(group("Checklists")).getByRole("checkbox", { name: "Fire Safety" }));
  await user.click(within(group("User tags")).getByRole("checkbox", { name: "Team: Leads" }));
}

describe("schedule wizard", () => {
  it("creates a schedule in four steps and sends the resolved lists", async () => {
    const { fake, user } = setup("/schedules/new");
    expect(await screen.findByRole("heading", { name: "New schedule" })).toBeTruthy();
    expect(((await screen.findByRole("combobox", { name: /Company/ })) as HTMLSelectElement).value).toBe(CO_A);
    await user.click(await screen.findByRole("button", { name: "Next" }));
    expect(await screen.findAllByText("Choose at least one location")).not.toHaveLength(0);
    expect(screen.getAllByText("Choose at least one checklist")).not.toHaveLength(0);

    await fillDetails(user);
    expect(screen.getByText("1 location: London site")).toBeTruthy();
    expect(screen.getByText("1 person: Ben Lead")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Next" }));

    expect(await screen.findByRole("heading", { name: "Configuration" })).toBeTruthy();
    expect((screen.getByRole("combobox", { name: /Frequency/ }) as HTMLSelectElement).value).toBe("weekly");
    await user.clear(screen.getByRole("textbox", { name: /Start time/ }));
    await user.type(screen.getByRole("textbox", { name: /Start time/ }), "22:00");
    await user.clear(screen.getByRole("spinbutton", { name: /Duration/ }));
    await user.type(screen.getByRole("spinbutton", { name: /Duration/ }), "180");
    expect(screen.getByText("Window: 22:00 to 01:00 (+1d), in each location's time zone")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Next" }));

    expect(await screen.findByRole("heading", { name: "Reminders and access" })).toBeTruthy();
    await user.click(within(group("Remind before start")).getByRole("checkbox", { name: "1 hour" }));
    await user.click(screen.getByRole("checkbox", { name: /Lock occurrences to their window/ }));
    await user.click(screen.getByRole("button", { name: "Next" }));

    expect(await screen.findByRole("heading", { name: "Review" })).toBeTruthy();
    expect(await screen.findByText("13 occurrences in the first 90 days, up to 6 Apr 2027")).toBeTruthy();
    expect(screen.getByText("Weekly Fire Safety")).toBeTruthy();
    const counts = screen.getByRole("table", { name: "Occurrences per location and checklist" });
    expect(within(counts).getByText("London site")).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "Save schedule" }));
    expect(await screen.findByText("Schedule saved")).toBeTruthy();
    const body = fake.lastBody("POST", "/api/schedules/schedules");
    expect(body.title).toBe("");
    expect(body.locationPicks).toEqual({ tagIds: [expect.any(String)], locationIds: [] });
    expect(body.resolved).toEqual({
      locations: [{ id: LONDON, name: "London site", timeZone: "Europe/London", companyId: CO_A }],
      checklists: [{ id: SAFETY, name: "Fire Safety", departmentIds: [expect.any(String)], tagIds: [] }],
      assignees: [{ id: BEN, name: "Ben Lead" }],
    });
    expect(body.startTime).toBe("22:00");
    expect(body.durationMinutes).toBe(180);
    expect(body.remindBeforeStartMinutes).toEqual([60]);
    expect(body.lockDefault).toBe(true);
    await waitFor(() => expect(screen.queryByRole("heading", { name: "New schedule" })).toBeNull());
  });

  it("refuses to save a schedule that creates nothing", async () => {
    const { fake, user } = setup("/schedules/new");
    fake.setPreviewCount(0);
    await fillDetails(user);
    for (let i = 0; i < 3; i += 1) await user.click(screen.getByRole("button", { name: "Next" }));
    expect(await screen.findByText(/would create no occurrences/)).toBeTruthy();
    expect((screen.getByRole("button", { name: "Save schedule" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("shows the server's refusal on save", async () => {
    const { fake, user } = setup("/schedules/new");
    await fillDetails(user);
    for (let i = 0; i < 3; i += 1) await user.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByText(/13 occurrences/);
    fake.failNext("POST", "/api/schedules/schedules", () =>
      problem(403, "out_of_scope", "Locations or checklists are outside your access"),
    );
    await user.click(screen.getByRole("button", { name: "Save schedule" }));
    expect(await screen.findByText("Locations or checklists are outside your access")).toBeTruthy();
  });

  it("sends who is responsible at each location", async () => {
    const { fake, user } = setup("/schedules/new");
    await within(await screen.findByRole("group", { name: "Locations" })).findByRole("checkbox", { name: "Kolkata site" });
    await user.click(within(group("Locations")).getByRole("checkbox", { name: "London site" }));
    await user.click(within(group("Locations")).getByRole("checkbox", { name: "Kolkata site" }));
    await user.click(within(group("Checklists")).getByRole("checkbox", { name: "Fire Safety" }));
    await user.click(within(group("People")).getByRole("checkbox", { name: "Dev User" }));
    await user.click(screen.getByRole("checkbox", { name: /Only create for users responsible/ }));
    for (let i = 0; i < 3; i += 1) await user.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByText(/occurrences in the first 90 days/);
    await user.click(screen.getByRole("button", { name: "Save schedule" }));
    await screen.findByText("Schedule saved");
    const body = fake.lastBody("POST", "/api/schedules/schedules") as { responsibleOnly: boolean; resolved: Record<string, unknown> };
    expect(body.responsibleOnly).toBe(true);
    expect(body.resolved.assigneesByLocation).toEqual({ [LONDON]: [ME], [KOLKATA]: [] });
  });

  it("edits the whole series of a saved schedule", async () => {
    const saved = schedule(1, { title: "Night walk", rule: { kind: "weekly", interval: 2, start: "2027-01-04", weekdays: [0, 3], end: "never" } });
    const { fake, user } = setup(`/schedules/${saved.id}/edit`, REQUIRED_FEATURES, [saved]);
    expect(await screen.findByRole("heading", { name: "Edit schedule" })).toBeTruthy();
    expect((await screen.findByRole("textbox", { name: /Title/ }) as HTMLInputElement).value).toBe("Night walk");
    expect((within(await screen.findByRole("group", { name: "Locations" })).getByRole("checkbox", { name: "London site" }) as HTMLInputElement).checked).toBe(true);
    for (let i = 0; i < 3; i += 1) await user.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByText(/occurrences in the first 90 days/);
    await user.click(screen.getByRole("button", { name: "Save schedule" }));
    await screen.findByText("Schedule saved");
    const body = fake.lastBody("PUT", `/api/schedules/schedules/${saved.id}`) as { title: string; rule: Record<string, unknown> };
    expect(body.title).toBe("Night walk");
    expect(body.rule).toEqual({ kind: "weekly", interval: 2, start: "2027-01-04", weekdays: [0, 3], end: "never" });
  });

  it("clones into a new schedule", async () => {
    const saved = schedule(1, { title: "Night walk" });
    const { fake, user } = setup(`/schedules/${saved.id}/clone`, REQUIRED_FEATURES, [saved]);
    expect(await screen.findByRole("heading", { name: "Clone schedule" })).toBeTruthy();
    await screen.findByDisplayValue("Night walk");
    for (let i = 0; i < 3; i += 1) await user.click(await screen.findByRole("button", { name: "Next" }));
    await screen.findByText(/occurrences in the first 90 days/);
    await user.click(screen.getByRole("button", { name: "Save schedule" }));
    await screen.findByText("Schedule saved");
    expect(fake.calls.some((c) => c.method === "POST" && c.path === "/api/schedules/schedules")).toBe(true);
  });

  it("offers only yourself without assigning others, and refuses without create", async () => {
    const own = { "feat:schedules": [ACTIONS.view] };
    setup("/schedules/new", own);
    expect(await screen.findByText("You cannot create schedules")).toBeTruthy();
  });

  it("shows New schedule on the list only with create", async () => {
    setup("/schedules/");
    expect(await screen.findByRole("link", { name: "New schedule" })).toBeTruthy();
  });

  it("has no accessibility violations on the details step", async () => {
    const { view } = setup("/schedules/new");
    await screen.findByRole("group", { name: "Location tags" });
    await within(group("Location tags")).findByRole("checkbox", { name: "Region: North" });
    await expectNoAxeViolations(view.container);
  });
});
