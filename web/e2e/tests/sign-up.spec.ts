import { expect, test } from "@playwright/test";
import { invitedSubject, signIn, testEmail } from "./helpers";

// 021 T3 (AC-021-01): someone new signs up from the sign-in page, gets the trial and its banner.

test("sign up for a free trial, then sign in as its Owner", async ({ page }) => {
  const email = testEmail("trial");
  await page.goto("/login");
  await page.getByRole("link", { name: "Start a 14-day free trial" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Start your free trial" })).toBeVisible();

  await page.getByLabel(/^Company name/).fill("Harbour Kitchens");
  await page.getByLabel(/^First name/).fill("Asha");
  await page.getByLabel(/^Last name/).fill("Rao");
  await page.getByLabel(/^Work email/).fill(email);
  await page.getByRole("button", { name: "Start free trial" }).click();

  await expect(page.getByRole("heading", { level: 1, name: "Check your email" })).toBeVisible();
  await expect(page.getByText("Your 14-day free trial has started.")).toBeVisible();
  await expect(page.getByText(/\/login\/HARBOURKITCH/)).toBeVisible();

  await signIn(page, invitedSubject(email));
  await expect(page.getByRole("status").filter({ hasText: "Free trial: 14 days left." })).toBeVisible();
});
