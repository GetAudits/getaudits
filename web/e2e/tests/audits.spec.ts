import { expect, test, type Page } from "@playwright/test";
import { createChecklist, signIn, USERS } from "./helpers";

// Feature 005 (T19): the audits remote and service through the gateway, with the relay carrying
// events between services. An admin publishes a checklist and schedules it for the auditor; the
// auditor starts the audit from the occurrence, answers offline, adds the photo one answer needs
// and submits; the occurrence completes and the list shows the score and rating.

const run = Date.now().toString(36);
const CHECKLIST = `E2E Kitchen check ${run}`;
const SCHEDULE = `E2E Kitchen round ${run}`;
const SITE = "Site One A";
const AUDITOR = "Demo auditor A";
const QUESTIONS = ["Is the floor clean?", "Are exits clear?", "Is the fridge cold?"];
/** The third question's "No" needs a photo (AC-005-04). */
const PHOTO_QUESTION = QUESTIONS[2];
/** A 1 by 1 pixel PNG, a real image the browser can decode and the service can sniff. */
const PIXEL = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg==",
  "base64",
);
const SLOW = { timeout: 30_000 };

/** Tomorrow where the browser runs, as YYYY-MM-DD. */
function tomorrow(): string {
  const d = new Date();
  d.setDate(d.getDate() + 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/** Adds a Yes / No / N/A question; with `photoOnNo`, the "No" answer needs a photo. */
async function addQuestion(page: Page, text: string, photoOnNo: boolean): Promise<void> {
  await page.getByRole("button", { name: "Add question to Section 1" }).click();
  await page.getByRole("dialog", { name: "Add a question to Section 1" }).getByRole("button", { name: /^Single choice/ }).click();
  const dialog = page.getByRole("dialog", { name: "Add Single choice question" });
  await dialog.getByRole("textbox", { name: /^Question/ }).fill(text);
  await dialog.getByRole("combobox", { name: "Answer preset" }).selectOption({ label: "Yes / No / N/A" });
  await dialog.getByRole("button", { name: "Use preset" }).click();
  if (photoOnNo) await dialog.getByRole("group", { name: "Answer 2" }).getByRole("checkbox", { name: "Photo required" }).check();
  await dialog.getByRole("button", { name: "Save question" }).click();
  await expect(dialog).toBeHidden();
}

/** Plans one occurrence tomorrow 09:00 to 11:00 at the site, assigned to the auditor. */
async function planOnce(page: Page): Promise<void> {
  await page.goto("/schedules/new");
  await expect(page.getByRole("heading", { name: "New schedule" })).toBeVisible(SLOW);
  await page.getByRole("textbox", { name: /^Title/ }).fill(SCHEDULE);
  await page.getByRole("group", { name: "Locations" }).getByRole("checkbox", { name: SITE }).check();
  await page.getByRole("group", { name: "Checklists" }).getByRole("checkbox", { name: CHECKLIST }).check();
  await page.getByRole("group", { name: "People" }).getByRole("checkbox", { name: AUDITOR }).check();
  await page.getByRole("button", { name: "Next" }).click();
  await expect(page.getByRole("heading", { name: "Configuration" })).toBeVisible();
  await page.getByRole("combobox", { name: /Frequency/ }).selectOption("once");
  await page.getByRole("textbox", { name: /^Date/ }).fill(tomorrow());
  await page.getByRole("textbox", { name: /Start time/ }).fill("09:00");
  await page.getByRole("spinbutton", { name: /Duration/ }).fill("120");
  await page.getByRole("button", { name: "Next" }).click();
  await expect(page.getByRole("heading", { name: "Reminders and access" })).toBeVisible();
  await page.getByRole("button", { name: "Next" }).click();
  await expect(page.getByRole("heading", { name: "Review" })).toBeVisible();
  await page.getByRole("button", { name: "Save schedule" }).click();
  await expect(page.getByText("Schedule saved")).toBeVisible();
}

/** Opens the schedule's occurrence in its side panel, from the occurrence list. */
async function openOccurrence(page: Page) {
  await page.goto("/schedules");
  await expect(page.getByRole("table", { name: "Schedule occurrences" })).toBeVisible(SLOW);
  const search = page.getByRole("searchbox", { name: "Search title, location, checklist or assignee" });
  await search.fill(SCHEDULE);
  await search.press("Enter");
  const row = page.getByRole("row").filter({ hasText: SCHEDULE });
  await expect(row).toHaveCount(1, SLOW);
  await row.getByRole("button", { name: `Actions for ${SCHEDULE}` }).click();
  return page.getByRole("complementary").or(page.getByRole("dialog")).filter({ hasText: "Locked to its window" });
}

const question = (page: Page, text: string) => page.getByRole("group", { name: new RegExp(text.replace("?", "\\?")) });
const saveStatus = (page: Page) => page.getByRole("status").filter({ hasText: /^(All changes saved|Saving|Offline|Could not save)/ });

test("an auditor runs a scheduled audit offline, adds a needed photo and submits", async ({ page, browser, context }) => {
  test.setTimeout(180_000);

  // Setup: the admin publishes a three-question checklist and schedules it for the auditor.
  const adminContext = await browser.newContext();
  const admin = await adminContext.newPage();
  await signIn(admin, USERS.admin);
  await createChecklist(admin, CHECKLIST);
  for (const text of QUESTIONS) await addQuestion(admin, text, text === PHOTO_QUESTION);
  await expect(admin.getByRole("status", { name: "Save status" })).toHaveText("Saved");
  await admin.getByRole("button", { name: "Publish" }).click();
  await expect(admin.getByText("Version 1 published.")).toBeVisible();
  await planOnce(admin);
  await adminContext.close();

  // AC-005-02: the auditor starts the audit from the occurrence. The audits service knows the
  // checklist only once the relay has delivered `checklist.changed`, so the start form may need
  // a moment to list it.
  await signIn(page, USERS.auditor);
  let panel = await openOccurrence(page);
  await panel.getByRole("link", { name: "Start audit" }).click();
  await expect(page.getByRole("heading", { name: "Start a new audit" })).toBeVisible(SLOW);
  await expect(page.getByText("Starting from a scheduled audit. The audit will be linked to it.")).toBeVisible();
  await expect(page.getByRole("radio", { name: new RegExp(CHECKLIST) })).toBeChecked(SLOW);
  await page.getByRole("button", { name: "Start", exact: true }).click();
  await expect(question(page, QUESTIONS[0])).toBeVisible(SLOW);
  const auditUrl = page.url();
  await expect(async () => {
    panel = await openOccurrence(page);
    await expect(panel).toContainText("In progress", { timeout: 2_000 });
  }).toPass({ timeout: 45_000 });
  await panel.getByRole("link", { name: "Open audit" }).click();
  await expect(page).toHaveURL(auditUrl);
  await expect(question(page, QUESTIONS[0])).toBeVisible(SLOW);

  // AC-005-05: offline, three answers are kept on the device; back online they are sent in order.
  await context.setOffline(true);
  await question(page, QUESTIONS[0]).getByRole("button", { name: /^Yes/ }).click();
  await question(page, QUESTIONS[1]).getByRole("button", { name: /^Yes/ }).click();
  await question(page, QUESTIONS[2]).getByRole("button", { name: /^No/ }).click();
  await expect(saveStatus(page)).toContainText("Offline: changes kept on this device");
  await context.setOffline(false);
  await expect(saveStatus(page)).toHaveText("All changes saved", SLOW);
  await page.reload();
  await expect(question(page, QUESTIONS[0]).getByRole("button", { name: /^Yes/ })).toHaveAttribute("aria-pressed", "true", SLOW);
  await expect(question(page, QUESTIONS[1]).getByRole("button", { name: /^Yes/ })).toHaveAttribute("aria-pressed", "true");
  await expect(question(page, QUESTIONS[2]).getByRole("button", { name: /^No/ })).toHaveAttribute("aria-pressed", "true");

  // AC-005-04: submit is refused naming the question that needs a photo; with the photo it goes.
  await page.getByRole("button", { name: "Submit audit" }).click();
  const issues = page.getByRole("alert").filter({ hasText: "Before you submit" });
  await expect(issues.getByRole("button", { name: `${PHOTO_QUESTION}: needs a photo` })).toBeVisible();
  await question(page, PHOTO_QUESTION).getByLabel("Take photo").setInputFiles({ name: "fridge.png", mimeType: "image/png", buffer: PIXEL });
  await expect(question(page, PHOTO_QUESTION).getByRole("button", { name: /^Open / })).toBeVisible(SLOW);
  await page.getByRole("button", { name: "Submit audit" }).click();

  // AC-005-01: Submitted, 2 of 3 (66.7%), Poor, one failed answer.
  const summary = page.locator("dl").filter({ hasText: "Failed answers" });
  await expect(summary).toContainText("Submitted", SLOW);
  await expect(summary).toContainText("2 of 3");
  await expect(summary).toContainText("Poor");
  await expect(summary.locator("dt", { hasText: "Failed answers" }).locator("+ dd")).toHaveText("1");

  // AC-005-02: the relay carries `audit.submitted` to schedules; the occurrence completes.
  await expect(async () => {
    panel = await openOccurrence(page);
    await expect(panel).toContainText("Completed", { timeout: 2_000 });
  }).toPass({ timeout: 45_000 });
  await expect(panel.getByRole("link", { name: "Open audit" })).toBeVisible();

  // The list shows the score and rating. It opens on the last 30 days; the audit is dated
  // tomorrow (the occurrence's day), so the range is widened to it.
  await page.goto("/audits");
  await page.getByRole("button", { name: /^Dates(:|$)/, expanded: false }).click();
  await page.getByRole("textbox", { name: "Date to" }).fill(tomorrow());
  const listed = page.getByRole("row").filter({ hasText: CHECKLIST });
  await expect(listed).toHaveCount(1, SLOW);
  // AC-014-06: the list shows the score as the kit Instrument, figure then detail.
  await expect(listed.locator(".ga-instrument")).toHaveText("66.7%2 of 3");
  await expect(listed).toContainText("Poor");
  expect(auditUrl).toContain("/audits/");
});
