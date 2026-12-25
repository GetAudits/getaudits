import { expect, test } from "@playwright/test";
import { invitedSubject, signIn, testEmail } from "./helpers";

// 024 T4 (AC-024-01, 02): a new company has no location and no checklist, and starts its first
// audit from one page: both are added right there, over the start form.

test("a new company starts its first audit without leaving the page", async ({ page }) => {
  test.setTimeout(180_000);
  const email = testEmail("firstaudit");
  await page.goto("/sign-up");
  await page.getByLabel(/^Company name/).fill("Quayside Cafe");
  await page.getByLabel(/^First name/).fill("Asha");
  await page.getByLabel(/^Last name/).fill("Rao");
  await page.getByLabel(/^Work email/).fill(email);
  await page.getByRole("button", { name: "Start free trial" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Check your email" })).toBeVisible();
  await signIn(page, invitedSubject(email));

  await page.goto("/audits/start");
  const place = page.getByRole("combobox", { name: /^Location/ });
  await expect(place).toBeVisible();

  await page.getByRole("button", { name: "Add location" }).click();
  const location = page.getByRole("dialog");
  await location.getByLabel(/^Name/).fill("Quayside kitchen");
  await location.getByRole("button", { name: /^(Save|Add|Create)/ }).last().click();
  await expect(location).toBeHidden();
  await expect(place.locator("option:checked")).toHaveText(/Quayside kitchen/);

  await page.getByRole("button", { name: "Add checklist" }).click();
  const checklist = page.getByRole("dialog", { name: "Add checklist" });
  await checklist.getByRole("radio").first().check();
  await checklist.getByLabel(/^Checklist name/).fill("Opening checks");
  await checklist.getByRole("button", { name: "Add checklist" }).click();
  await expect(checklist).toBeHidden();

  // Audits hears of the checklist through the relay, then the page chooses it.
  await expect(page.getByRole("radio", { name: /Opening checks/ })).toBeChecked({ timeout: 90_000 });
  await expect(place.locator("option:checked")).toHaveText(/Quayside kitchen/);
  expect(new URL(page.url()).pathname).toBe("/audits/start");
  await page.getByRole("button", { name: "Start", exact: true }).click();
  await expect(page).not.toHaveURL(/\/audits\/start/);
  await expect(page.getByText("Opening checks").first()).toBeVisible();

  // T5 (AC-024-06): a tag that does not exist yet is added from Use this template, under what was typed.
  await page.goto("/forms/templates?industry=retail");
  await page.getByRole("article").first().getByRole("link").click();
  await page.getByRole("button", { name: "Use this template" }).click();
  const details = page.getByRole("dialog", { name: "Use this template" });
  await details.getByLabel("Tags", { exact: true }).fill("High");
  await details.getByRole("button", { name: 'Add tag "High"' }).click();
  const tag = page.getByRole("dialog", { name: "Add tag" });
  await tag.getByLabel(/^New category name/).fill("Risk");
  await tag.getByRole("button", { name: "Create tag" }).click();
  await expect(tag).toBeHidden();
  await expect(details.getByRole("button", { name: "Remove Risk: High" })).toBeVisible();
});
