import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it } from "vitest";
import App from "../src/App";
import { REQUIRED_FEATURES } from "../src/features";
import { chips, initialQuery, last30Days, toServer } from "../src/list/auditsApi";
import { AuditsPage } from "../src/list/AuditsPage";
import { expectNoAxeViolations } from "./a11y";
import { CO_B, DEPT, fakeAudits, GRACE, KOLKATA, problem, row, SAFETY } from "./fakeAudits";

const SAMPLE = [
  row(1),
  row(2, {
    companyId: CO_B,
    companyName: "Company B",
    locationId: KOLKATA,
    locationName: "Kolkata site",
    timeZone: "Asia/Kolkata",
    updatedAt: "2027-01-11T09:00:00Z",
    auditorId: GRACE,
    auditorName: "Grace Hopper",
    status: "in_progress",
    score: 0,
    maxScore: 10,
    percentage: 0,
    rating: "poor",
  }),
  row(3, { archived: true, checklistName: "Old walk" }),
];

/** More audits than the shortest page holds, so the pager shows. */
const MANY = Array.from({ length: 12 }, (_, i) => ({ ...SAMPLE[0]!, id: (i + 1).toString(16).padStart(32, "0") }));

function setup(features: Record<string, string[]> = REQUIRED_FEATURES, rows = SAMPLE) {
  const fake = fakeAudits(rows);
  const host = createFakeHost({ features, apiClient: fake.apiClient }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter>
      <HostProvider value={host}>
        <ToastProvider>
          <AuditsPage root="/audits/" />
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { fake, user, view };
}

describe("audits list", () => {
  it("shows the recorded columns with names, local times, score and rating", async () => {
    const { user } = setup();
    const table = await screen.findByRole("table", { name: "Audits" });
    const shown = () =>
      within(table)
        .getAllByRole("columnheader")
        .map((h) => h.textContent?.replace(/[^A-Za-z. ]/g, "").trim());
    // 023: the list opens with the columns people read; the chooser adds the rest.
    expect(shown()).toEqual(["Report no.", "Checklist", "Location", "Date", "Auditor", "Status", "Score", "Rating"]);
    await user.click(screen.getByRole("button", { name: "Columns" }));
    for (const name of ["Company", "Version", "Department", "Last updated"]) await user.click(screen.getByRole("checkbox", { name }));
    expect(shown()).toEqual([
      "Report no.",
      "Company",
      "Checklist",
      "Version",
      "Department",
      "Location",
      "Date",
      "Last updated",
      "Auditor",
      "Status",
      "Score",
      "Rating",
    ]);
    const kolkata = await within(table).findByRole("row", { name: /AUD-000002/ });
    expect(within(kolkata).getByText(/14:30/)).toBeTruthy();
    expect(within(kolkata).getByText("In progress")).toBeTruthy();
    expect(within(kolkata).getByText("Poor")).toBeTruthy();
    const first = within(table).getByRole("row", { name: /AUD-000001/ });
    // AC-014-06: the score is the kit Score, figure and detail.
    expect(first.querySelector(".ga-score")!.textContent).toBe("80%8 of 10");
    expect(within(first).getByText("Needs improvement")).toBeTruthy();
    await waitFor(() => expect(within(first).getByText("Kitchen")).toBeTruthy());
    expect(within(first).getByRole("link", { name: "AUD-000001" }).getAttribute("href")).toBe(`/audits/${row(1).id}`);
    expect(within(table).queryByText("Old walk")).toBeNull();
  });

  it("links an audit started with a group to the group (FR-009-28)", async () => {
    setup(REQUIRED_FEATURES, [row(1, { groupRef: "0".repeat(30) + "95", groupName: "Morning round" }), row(2)]);
    const table = await screen.findByRole("table", { name: "Audits" });
    const grouped = await within(table).findByRole("row", { name: /AUD-000001/ });
    expect(within(grouped).getByRole("link", { name: "Group: Morning round" }).getAttribute("href")).toBe(`/audits/groups/${"0".repeat(30)}95`);
    expect(within(within(table).getByRole("row", { name: /AUD-000002/ })).queryByRole("link", { name: /Group:/ })).toBeNull();
  });

  it("asks for the last 30 days by default, newest change first", async () => {
    const { fake } = setup();
    await screen.findByRole("table", { name: "Audits" });
    const q = fake.lastList();
    expect([q.get("dateFrom"), q.get("dateTo")]).toEqual(Object.values(last30Days()));
    expect([q.get("sort"), q.get("direction"), q.get("archived")]).toEqual(["updatedAt", "desc", "false"]);
  });

  it("filters, shows removable chips with names and clears them", async () => {
    const { user, fake } = setup();
    await screen.findByRole("table", { name: "Audits" });
    await user.click(within(screen.getByRole("search", { name: "Filters" })).getByRole("button", { name: /^Company/ }));
    await waitFor(() => expect(screen.getByRole("option", { name: "Company B" })).toBeTruthy());
    await user.selectOptions(screen.getByRole("combobox", { name: "Company" }), "Company B");
    await waitFor(() => expect(fake.lastList().getAll("companyId")).toEqual([CO_B]));
    expect(screen.getByRole("button", { name: "Company: Company B" })).toBeTruthy();
    await user.click(within(screen.getByRole("search", { name: "Filters" })).getByRole("button", { name: /^Status/ }));
    await user.selectOptions(screen.getByRole("combobox", { name: "Status" }), "In progress");
    await waitFor(() => expect(fake.lastList().get("status")).toBe("in_progress"));
    const chipList = screen.getByRole("list", { name: "Applied filters" });
    expect(within(chipList).getByRole("button", { name: "Remove filter Company: Company B" })).toBeTruthy();
    await user.click(within(chipList).getByRole("button", { name: "Remove filter Status: In progress" }));
    await waitFor(() => expect(fake.lastList().get("status")).toBeNull());
    expect(fake.lastList().getAll("companyId")).toEqual([CO_B]);
    await user.click(screen.getByRole("button", { name: "Clear all" }));
    await waitFor(() => expect(fake.lastList().getAll("companyId")).toEqual([]));
    expect(screen.queryByRole("list", { name: "Applied filters" })).toBeNull();
  });

  it("offers versions only for the chosen checklist", async () => {
    const { user, fake } = setup();
    await screen.findByRole("table", { name: "Audits" });
    await user.click(within(screen.getByRole("search", { name: "Filters" })).getByRole("button", { name: /^Checklist/ }));
    const version = screen.getByRole("combobox", { name: "Version" }) as HTMLSelectElement;
    expect(version.disabled).toBe(true);
    await waitFor(() => expect(screen.getByRole("option", { name: "Fire Safety" })).toBeTruthy());
    await user.selectOptions(screen.getByRole("combobox", { name: "Checklist" }), "Fire Safety");
    await user.selectOptions(version, "Version 2");
    await waitFor(() => expect(fake.lastList().get("versionNumber")).toBe("2"));
    expect(fake.lastList().getAll("checklistId")).toEqual([SAFETY]);
  });

  it("sorts by a column and pages with the recorded sizes", async () => {
    const { user, fake } = setup(REQUIRED_FEATURES, MANY);
    const table = await screen.findByRole("table", { name: "Audits" });
    await user.click(within(table).getByRole("button", { name: /Report no\./ }));
    await waitFor(() => expect(fake.lastList().get("sort")).toBe("reportNo"));
    const size = screen.getByLabelText("Rows per page");
    expect(within(size).getAllByRole("option").map((o) => o.textContent)).toEqual(["10", "15", "25", "50", "100"]);
    await user.selectOptions(size, "50");
    await waitFor(() => expect(fake.lastList().get("size")).toBe("50"));
  });

  it("lists archived audits and restores one with archive access", async () => {
    const { user, fake } = setup();
    await screen.findByRole("table", { name: "Audits" });
    await user.click(screen.getByLabelText("Archived"));
    const table = await screen.findByRole("table", { name: "Archived audits" });
    expect(await within(table).findByText("Old walk")).toBeTruthy();
    await user.click(within(table).getByRole("button", { name: "Restore AUD-000003" }));
    await waitFor(() => expect(fake.calls.some((c) => c.method === "POST" && c.path.endsWith("/restore"))).toBe(true));
    expect(await screen.findByText("AUD-000003 restored")).toBeTruthy();
    await waitFor(() => expect(within(table).queryByText("Old walk")).toBeNull());
  });

  it("offers no restore without archive access", async () => {
    const { user } = setup({ "feat:audits": ["audit:portal:view"] });
    await screen.findByRole("table", { name: "Audits" });
    await user.click(screen.getByLabelText("Archived"));
    const table = await screen.findByRole("table", { name: "Archived audits" });
    expect(await within(table).findByText("Old walk")).toBeTruthy();
    expect(within(table).queryByRole("button", { name: /Restore/ })).toBeNull();
  });

  it("shows an error with a retry", async () => {
    const fake = fakeAudits(SAMPLE);
    fake.failNext("GET", "/api/audits/audits", () => problem(500, "server_error", "Boom"));
    const host = createFakeHost({ features: REQUIRED_FEATURES, apiClient: fake.apiClient }).host();
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <HostProvider value={host}>
          <ToastProvider>
            <AuditsPage root="/audits/" />
          </ToastProvider>
        </HostProvider>
      </MemoryRouter>,
    );
    expect(await screen.findByText("Could not load audits")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: /Try again/ }));
    expect(await screen.findByRole("table", { name: "Audits" })).toBeTruthy();
  });

  it("has no accessibility violations", async () => {
    const { view } = setup();
    const table = await screen.findByRole("table", { name: "Audits" });
    await waitFor(() => expect(within(table).getAllByText("AUD-000001").length).toBeGreaterThan(0));
    await expectNoAxeViolations(view.container);
  });
});

describe("list model", () => {
  it("builds the server query and the chips", () => {
    const q = { ...initialQuery(new Date(2027, 0, 31)), companyId: CO_B, scoreMin: "70", departmentId: DEPT };
    expect([q.dateFrom, q.dateTo]).toEqual(["2027-01-02", "2027-01-31"]);
    const server = toServer(q);
    expect(server.companyId).toEqual([CO_B]);
    expect(server.scoreMin).toBe(70);
    expect(server.status).toBeUndefined();
    const names = { company: () => "Company B", checklist: () => "", department: () => "Kitchen", location: () => "", auditor: () => "" };
    expect(chips(q, names).map((c) => c.label)).toEqual(["Company: Company B", "Department: Kitchen", "Score from 70%"]);
  });
});

describe("App", () => {
  it("says so without view access", () => {
    const fake = fakeAudits([]);
    const host = createFakeHost({ features: { "feat:schedules": [] }, apiClient: fake.apiClient }).host();
    render(
      <MemoryRouter initialEntries={["/audits/"]}>
        <HostProvider value={host}>
          <Routes>
            <Route path="/audits/*" element={<App />} />
          </Routes>
        </HostProvider>
      </MemoryRouter>,
    );
    expect(screen.getByText("No access to audits")).toBeTruthy();
  });

  it("opens the list at the module root", async () => {
    const fake = fakeAudits(SAMPLE);
    const host = createFakeHost({ features: REQUIRED_FEATURES, apiClient: fake.apiClient }).host();
    render(
      <MemoryRouter initialEntries={["/audits/"]}>
        <HostProvider value={host}>
          <ToastProvider>
            <Routes>
              <Route path="/audits/*" element={<App />} />
            </Routes>
          </ToastProvider>
        </HostProvider>
      </MemoryRouter>,
    );
    expect(await screen.findByRole("table", { name: "Audits" })).toBeTruthy();
  });
});
