import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { apiAs, mails, seed, testEmail, USERS } from "./helpers";

// Feature 034: someone who forgot their password asks for a link, chooses a new one and is signed in.

const PASSWORD = "Harbour-light-41";

const linksTo = (email: string) =>
  mails()
    .filter((m) => m.to === email)
    .flatMap((m) => m.text.match(/https?:\/\/\S+\/reset-password#\S+/) ?? []);

async function ask(page: Page, email: string): Promise<void> {
  await page.goto("/forgot-password");
  await page.getByLabel(/^Email/).fill(email);
  await page.getByRole("button", { name: "Send the link" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Check your email" })).toBeVisible();
}

/** Nothing sideways, and no serious accessibility problem, in the page's current theme. */
async function looksRight(page: Page): Promise<void> {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations.filter((v) => v.impact === "serious" || v.impact === "critical")).toEqual([]);
}

test("a person chooses a new password from a link, once, on a phone", async ({ browser, request }) => {
  const email = testEmail("forgetful");
  const admin = await apiAs(request, USERS.admin);
  const invited = await admin("POST", "/users/invite", {
    firstName: "Test",
    lastName: "Forgetful",
    email,
    licenceType: "LITE",
    roleId: seed().a.roles.Auditor!,
  });
  expect(invited.status, JSON.stringify(invited.body)).toBe(201);

  const phone = { viewport: { width: 390, height: 844 }, colorScheme: "dark" as const };
  const page = await (await browser.newContext(phone)).newPage();
  await ask(page, email);
  await looksRight(page);
  await expect.poll(() => linksTo(email)).toHaveLength(1);
  const [link] = linksTo(email);

  await page.goto(link!);
  await expect(page.getByText(`For ${email}`)).toBeVisible();
  await looksRight(page);
  await page.getByLabel(/^New password/).fill("short");
  await page.getByRole("button", { name: "Set password and sign in" }).click();
  await expect(page.getByText("Choose a password that meets every rule.")).toBeVisible();
  await page.getByLabel(/^New password/).fill(PASSWORD);
  await page.getByRole("button", { name: "Set password and sign in" }).click();
  // Signed in: on a phone the menu is along the bottom, so its links show and its box does not.
  await expect(page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Today", exact: true })).toBeVisible();
  await expect.poll(() => mails().filter((m) => m.to === email).at(-1)?.subject).toBe("Your GetAudits password was changed");

  // The link works once (AC-034-02).
  const again = await (await browser.newContext()).newPage();
  await again.goto(link!);
  await expect(again.getByRole("heading", { level: 1, name: "This link no longer works" })).toBeVisible();
  await looksRight(again);
});

test("an address without an account gets the same answer and no email", async ({ page }) => {
  const email = testEmail("stranger");
  await ask(page, email);
  await expect(page.getByRole("status")).toContainText(`If ${email} has a GetAudits account`);
  expect(mails().filter((m) => m.to === email)).toEqual([]);
});
