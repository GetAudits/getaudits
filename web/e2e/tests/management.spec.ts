import { expect, test } from "@playwright/test";
import { apiAs, invitedSubject, publishedChecklist, seed, signIn, testEmail, USERS } from "./helpers";

// Feature 009 (T13; FR-009-14 to 17; AC-009-11): the management view and configuration health
// through the gateway. The management figures are worked out by the analytics service tests;
// here a manager with a new direct report shows in the Management tab with a drill down, and
// configuration health runs every check against the real services and links a fresh
// unscheduled checklist to the page that fixes it.

const run = Date.now().toString(36);
// Gaps list at most 50 per check, by name; a leading 0 keeps this one on the list.
const CHECKLIST = `0 E2E Health check ${run}`;
const SLOW = { timeout: 60_000 };

test("a manager shows in the management view and drills down to their team's locations (FR-009-14)", async ({
  page,
  browser,
  request,
}) => {
  const platform = await apiAs(request, USERS.admin);
  const data = seed().a;
  const manager = data.users.admin!.id;
  const email = testEmail("management-report");
  const res = await platform("POST", "/users/invite", {
    firstName: "Test",
    lastName: `report ${run}`,
    email,
    licenceType: "LITE",
    roleId: data.roles.Auditor,
    reportsToUserId: manager,
  });
  expect(res.status, JSON.stringify(res.body)).toBe(201);
  // An invited person joins the team once they have signed in (team counts active people).
  const reportContext = await browser.newContext();
  await signIn(await reportContext.newPage(), invitedSubject(email));
  await reportContext.close();
  const me = await platform("GET", `/users/${manager}`);
  const name = (me.body as { name: string }).name;

  await signIn(page, USERS.admin);
  await page.goto("/analytics/management");
  await expect(page.getByRole("heading", { name: "Management view" })).toBeVisible();
  const table = page.getByRole("table", { name: "Managers and their teams' figures" });
  const row = table.getByRole("row").filter({ has: page.getByRole("link", { name, exact: true }) });
  await expect(row).toBeVisible(SLOW);

  await row.getByRole("link", { name, exact: true }).click();
  await expect(page.getByRole("heading", { name: `${name}'s team by location` })).toBeVisible();
  await page.getByRole("link", { name: "Back to the management view" }).click();

  await page.getByRole("tab", { name: "Contracts" }).click();
  await expect(page.getByRole("tabpanel")).toBeVisible();
  await page.getByRole("tab", { name: "Benchmarking" }).click();
  await expect(page.getByRole("group", { name: "All locations" })).toBeVisible();
});

test("configuration health runs every check and links an unscheduled checklist to its fix (FR-009-17)", async ({
  page,
}) => {
  await signIn(page, USERS.admin);
  await publishedChecklist(page, CHECKLIST);

  await page.goto("/analytics/configuration-health");
  await expect(page.getByRole("heading", { name: "Configuration health" })).toBeVisible();
  await page.getByRole("button", { name: "Re-run check" }).click();
  await expect(page.getByText(/^Last run .* by /)).toBeVisible(SLOW);
  // Every owning service answered: no check reads "Could not run".
  await expect(page.getByText("Could not run")).toHaveCount(0);

  const gaps = page.getByRole("list", { name: "Published checklists not scheduled anywhere: gaps" });
  const fix = gaps.getByRole("link", { name: `Fix ${CHECKLIST}` });
  await expect(fix).toBeVisible();
  await fix.click();
  await expect(page).toHaveURL(/\/schedules\/new$/);
});
