import { expect, test } from "@playwright/test";
import { signIn, USERS } from "./helpers";

// Feature 025: the GetAudits logo opens a page listing every screen the person may open.

test("the logo opens every screen by area, and a screen opens from there (AC-025-01)", async ({ page }) => {
  await signIn(page, USERS.admin);
  await page.goto("/configuration/locations");
  const menu = page.getByRole("navigation", { name: "Main" });
  await menu.getByRole("link", { name: "GetAudits home" }).click();
  await expect(page).toHaveURL(/\/home$/);
  await expect(page.getByRole("heading", { level: 1, name: "GetAudits" })).toBeVisible();
  const all = page.getByRole("navigation", { name: "All screens" });
  for (const area of ["Today", "Audits", "Actions", "Checklists", "Insights", "Setup"]) {
    await expect(all.getByRole("heading", { level: 2, name: new RegExp(`^${area} \\d+$`) })).toBeVisible();
  }
  await all.getByRole("link", { name: /^Start an audit/ }).click();
  await expect(page).toHaveURL(/\/audits\/start$/);
});

test("on a phone the shield in the header opens it (FR-025-01)", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await signIn(page, USERS.admin);
  await page.goto("/configuration/locations");
  await page.getByRole("banner").getByRole("link", { name: "GetAudits home" }).click();
  await expect(page).toHaveURL(/\/home$/);
  await expect(page.getByRole("navigation", { name: "All screens" })).toBeVisible();
});
