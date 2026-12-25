import { expect, test, type Page } from "@playwright/test";
import { apiAs, publishedChecklist, seed, signIn, USERS, openFromMenu } from "./helpers";

// Feature 004 (T16): the schedules remote and service through the gateway, as CloudFront routes
// them in AWS. One admin plans two weekly schedules; the auditor sees only their own; a skip needs
// a reason and the right capability.

const run = Date.now().toString(36);
const CHECKLIST = `E2E Rounds ${run}`;
const MINE = `E2E Monday rounds ${run}`;
const OTHERS = `E2E Admin rounds ${run}`;
const SECOND_SITE = `E2E London site ${run}`;
const FIRST_SITE = "Site One A";
const AUDITOR = "Demo auditor A";
const ADMIN = "Demo admin A";
const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

/** The next Monday after today, as YYYY-MM-DD (today's date where the browser runs). */
function nextMonday(): string {
  const d = new Date();
  d.setDate(d.getDate() + (((8 - d.getDay()) % 7) || 7));
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/** Plans a weekly Monday 09:00 schedule for two hours through the four-step form. */
async function planSchedule(page: Page, title: string, locations: string[], person: string): Promise<void> {
  await page.goto("/schedules/new");
  await expect(page.getByRole("heading", { name: "New schedule" })).toBeVisible();
  await page.getByRole("textbox", { name: /^Title/ }).fill(title);
  const where = page.getByRole("group", { name: "Locations" });
  for (const name of locations) await where.getByRole("checkbox", { name }).check();
  await page.getByRole("group", { name: "Checklists" }).getByRole("checkbox", { name: CHECKLIST }).check();
  await page.getByRole("group", { name: "People" }).getByRole("checkbox", { name: person }).check();
  await page.getByRole("button", { name: "Next" }).click();

  await expect(page.getByRole("heading", { name: "Configuration" })).toBeVisible();
  await page.getByRole("combobox", { name: /Frequency/ }).selectOption("weekly");
  await page.getByLabel(/^Start date/).fill(nextMonday());
  const on = page.getByRole("group", { name: "On" });
  for (const day of WEEKDAYS) await on.getByRole("checkbox", { name: day }).setChecked(day === "Monday");
  await page.getByRole("textbox", { name: /Start time/ }).fill("09:00");
  await page.getByRole("spinbutton", { name: /Duration/ }).fill("120");
  await expect(page.getByText("Window: 09:00 to 11:00, in each location's time zone")).toBeVisible();
  await page.getByRole("button", { name: "Next" }).click();

  await expect(page.getByRole("heading", { name: "Reminders and access" })).toBeVisible();
  await page.getByRole("button", { name: "Next" }).click();
  await expect(page.getByRole("heading", { name: "Review" })).toBeVisible();
  const counts = page.getByRole("table", { name: "Occurrences per location and checklist" });
  for (const name of locations) await expect(counts.getByText(name)).toBeVisible();
  await page.getByRole("button", { name: "Save schedule" }).click();
  await expect(page.getByText("Schedule saved")).toBeVisible();
}

/** The list filtered to one title, as rows. The first load of a session also fetches the access
 * grant for the schedules service, so the list gets more time than the default. */
const LIST = { timeout: 30_000 };
async function rowsFor(page: Page, title: string) {
  await page.goto("/schedules");
  await expect(page.getByRole("table", { name: "Schedule occurrences" })).toBeVisible(LIST);
  const search = page.getByRole("searchbox", { name: "Search title, location, checklist or assignee" });
  await search.fill(title);
  await search.press("Enter");
  return page.getByRole("row").filter({ hasText: title });
}

test.describe.serial("schedules", () => {
  // AC-004-01 and AC-004-07.
  test("an admin plans weekly schedules and the auditor sees only their own", async ({ page, browser, request }) => {
    const admin = await apiAs(request, USERS.admin);
    const site = await admin("POST", "/locations", {
      name: SECOND_SITE,
      companyId: seed().a.companies[0],
      timeZone: "Europe/London",
    });
    expect(site.status, JSON.stringify(site.body)).toBe(201);

    await signIn(page, USERS.admin);
    await publishedChecklist(page, CHECKLIST);
    await planSchedule(page, MINE, [FIRST_SITE, SECOND_SITE], AUDITOR);
    await planSchedule(page, OTHERS, [FIRST_SITE], ADMIN);

    // AC-004-01: one occurrence each Monday at each location, 09:00 to 11:00 in that location's
    // own time zone (Asia/Kolkata and Europe/London). The 14-day list shows the next two Mondays.
    const rows = await rowsFor(page, MINE);
    await expect(rows).toHaveCount(4, LIST);
    for (const name of [FIRST_SITE, SECOND_SITE]) await expect(rows.filter({ hasText: name })).toHaveCount(2);
    for (const row of await rows.all()) await expect(row).toContainText("09:00 to 11:00");

    // AC-004-07: the auditor, who may not see others' occurrences, sees theirs and not the admin's.
    const context = await browser.newContext();
    const auditor = await context.newPage();
    await signIn(auditor, USERS.auditor);
    await openFromMenu(auditor, "Audits", "Schedules");
    await expect(await rowsFor(auditor, MINE)).toHaveCount(4, LIST);
    await expect(await rowsFor(auditor, OTHERS)).toHaveCount(0);
    await expect(auditor.getByRole("link", { name: "New schedule" })).toHaveCount(0);
    await context.close();
  });

  // AC-004-04.
  test("skipping needs a reason, and an auditor without skip cannot", async ({ page, browser }) => {
    await signIn(page, USERS.admin);
    const rows = await rowsFor(page, MINE);
    await expect(rows).toHaveCount(4, LIST);
    const first = rows.first();
    const title = MINE;
    await first.getByRole("button", { name: `Actions for ${title}` }).click();
    await page.getByRole("button", { name: "Skip", exact: true }).click();
    const dialog = page.getByRole("dialog", { name: "Skip occurrence" });
    await dialog.getByRole("button", { name: "Skip occurrence" }).click();
    await expect(dialog.getByText("Enter a reason")).toBeVisible();
    await dialog.getByRole("textbox", { name: /Reason/ }).fill("Site closed for the holiday");
    await dialog.getByRole("button", { name: "Skip occurrence" }).click();
    await expect(page.getByText("Occurrence skipped")).toBeVisible();
    await expect(page.getByText("Site closed for the holiday").first()).toBeVisible();

    const context = await browser.newContext();
    const auditor = await context.newPage();
    await signIn(auditor, USERS.auditor);
    const theirs = await rowsFor(auditor, MINE);
    await expect(theirs).toHaveCount(4, LIST);
    await theirs.filter({ hasNotText: "Skipped" }).first().getByRole("button", { name: `Actions for ${title}` }).click();
    await expect(auditor.getByRole("button", { name: "Show activity" })).toBeVisible();
    await expect(auditor.getByRole("button", { name: "Skip", exact: true })).toHaveCount(0);
    await context.close();
  });
});
