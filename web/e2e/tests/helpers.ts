import { expect, type Page } from "@playwright/test";

/** Seeded test users (services/platform/src/getaudits_platform/seed.py, prefix E2E). */
export const USERS = {
  admin: "e2e-a-admin",
  auditor: "e2e-a-auditor",
} as const;

/** Signs in through the host's fake sign-in page and waits for the shell. */
export async function signIn(page: Page, subject: string): Promise<void> {
  await page.goto("/");
  await page.getByLabel("Test user subject").fill(subject);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("combobox", { name: "Company" })).toBeVisible();
}

/** Picks a company in the host's switcher by the start of its name. */
export async function selectCompany(page: Page, name: string): Promise<void> {
  const switcher = page.getByRole("combobox", { name: "Company" });
  const value = await switcher.locator("option", { hasText: name }).getAttribute("value");
  if (!value) throw new Error(`No company option containing "${name}"`);
  await switcher.selectOption(value);
}
