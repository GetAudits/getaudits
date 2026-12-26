import { expect, test } from "@playwright/test";
import { selectCompany, signIn, USERS } from "./helpers";

// AC-001-01: after a company switch the remote shows only the new company's rows, and no row of
// the first company stays in the page.
test("switching company reloads the remote for the new company only", async ({ page }) => {
  await signIn(page, USERS.admin);
  await selectCompany(page, "Company One A");
  await page.goto("/configuration/locations");

  // The name cell also holds a checkbox (032), the city and the time zone; the menu cell names it too.
  const table = page.getByRole("table", { name: "Locations" });
  await expect(table.getByRole("cell", { name: /^Choose Site One A/ })).toBeVisible();

  await selectCompany(page, "Company Two A");

  await expect(table.getByRole("cell", { name: /^Choose Site Two A/ })).toBeVisible();
  await expect(page.getByText("Site One A")).toHaveCount(0);
  await expect(page).toHaveURL(/\/configuration\/locations$/);
});
