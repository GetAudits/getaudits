import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it } from "vitest";
import App from "../src/App";
import { ACTIONS, REQUIRED_FEATURES } from "../src/features";
import { COLUMNS } from "../src/import/importModel";
import { expectNoAxeViolations } from "./a11y";
import { BEN, CO_A, fakeSchedules, LONDON, problem, SAFETY } from "./fakeSchedules";

const COMPANIES = [{ id: CO_A, name: "Company A", code: "A" }];

function setup(features: Record<string, string[]> = REQUIRED_FEATURES, path = "/schedules/import") {
  const fake = fakeSchedules([]);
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

const GOOD: Record<string, string> = {
  title: "Weekly fire check",
  company_code: "A",
  location_codes: "LON-1",
  checklist_names: "Fire Safety",
  assignee_emails: "ben@example.test",
  frequency: "weekly",
  weekdays: "Mon",
  start_date: "2027-01-04",
  start_time: "09:00",
  duration_minutes: "60",
};

function file(...rows: Record<string, string>[]): File {
  const text = [COLUMNS.join(","), ...rows.map((r) => COLUMNS.map((c) => r[c] ?? "").join(","))].join("\n");
  return new File([text], "schedules.csv", { type: "text/csv" });
}

async function choose(user: ReturnType<typeof userEvent.setup>, f: File) {
  await user.upload(await screen.findByLabelText("CSV file"), f);
}

describe("import schedules (FR-004-26, AC-004-08)", () => {
  it("offers the template as a CSV download", async () => {
    setup();
    const link = await screen.findByRole("link", { name: "Download template" });
    expect(link.getAttribute("download")).toBe("schedules-template.csv");
    const href = link.getAttribute("href")!;
    expect(href.startsWith("data:text/csv;charset=utf-8,")).toBe(true);
    expect(decodeURIComponent(href.slice(href.indexOf(",") + 1)).split("\n")[0]).toBe(COLUMNS.join(","));
  });

  it("checks every row and imports nothing while one row is bad", async () => {
    const { fake, user } = setup();
    await choose(user, file(GOOD, { ...GOOD, title: "Bad row", location_codes: "NOPE" }));
    const table = await screen.findByRole("table", { name: "Rows in the file" });
    const bad = within(table).getByRole("row", { name: /Bad row/ });
    expect(within(bad).getByText("location code NOPE is not an active location you can schedule in Company A")).toBeTruthy();
    expect(within(within(table).getByRole("row", { name: /Weekly fire check/ })).getByText("Ready")).toBeTruthy();
    expect(screen.getByText("1 of 2 rows have problems. Fix the file and choose it again; nothing is imported until every row is ready.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /^Import/ })).toBeNull();
    expect(fake.calls.some((c) => c.path === "/api/schedules/schedules/import")).toBe(false);
  });

  it("imports a good file in one request and returns to the list", async () => {
    const { fake, user } = setup();
    await choose(user, file(GOOD, { ...GOOD, title: "Second", weekdays: "Fri" }));
    await user.click(await screen.findByRole("button", { name: "Import 2 schedules" }));
    expect(await screen.findByText("2 schedules imported")).toBeTruthy();
    const body = fake.lastBody("POST", "/api/schedules/schedules/import") as { rows: Record<string, unknown>[] };
    expect(body.rows).toHaveLength(2);
    expect(body.rows[0]).toMatchObject({
      companyId: CO_A,
      locationPicks: { locationIds: [LONDON] },
      checklistPicks: { checklistIds: [SAFETY] },
      assigneePicks: { userIds: [BEN] },
    });
    expect(await screen.findByRole("heading", { name: "Schedules" })).toBeTruthy();
  });

  it("shows the server's refusal against each row", async () => {
    const { fake, user } = setup();
    fake.failNext("POST", "/api/schedules/schedules/import", () =>
      problem(422, "import_failed", "1 of 2 rows cannot be imported; nothing was created", {
        rows: [{ row: 2, code: "no_occurrences", message: "This schedule creates no occurrences" }],
      }),
    );
    await choose(user, file(GOOD, { ...GOOD, title: "Second" }));
    await user.click(await screen.findByRole("button", { name: "Import 2 schedules" }));
    const table = await screen.findByRole("table", { name: "Rows in the file" });
    const second = within(table).getByRole("row", { name: /Second/ });
    expect(await within(second).findByText("This schedule creates no occurrences")).toBeTruthy();
    expect(screen.getByRole("alert").textContent).toContain("nothing was created");
  });

  it("refuses a file with the wrong columns", async () => {
    const { user } = setup();
    await choose(user, new File(["title,colour\nA,red"], "x.csv", { type: "text/csv" }));
    expect((await screen.findByRole("alert")).textContent).toContain("Missing columns");
  });

  it("is offered only with create", async () => {
    setup({ "feat:schedules": [ACTIONS.view] });
    expect(await screen.findByText("You cannot import schedules")).toBeTruthy();
    setup(REQUIRED_FEATURES, "/schedules/");
    expect(await screen.findByRole("link", { name: "Import schedules" })).toBeTruthy();
  });

  it("has no accessibility violations with rows listed", async () => {
    const { user, view } = setup();
    await choose(user, file(GOOD, { ...GOOD, title: "Bad row", location_codes: "NOPE" }));
    await screen.findByRole("table", { name: "Rows in the file" });
    await expectNoAxeViolations(view.container);
  });
});
