import { expect, test } from "@playwright/test";
import { signIn, USERS } from "./helpers";

// AC-001-02: an Auditor (LITE, without the configuration features) gets no Configuration menu
// item, and opening the module directly shows "not allowed" without downloading it.
test("an auditor sees no Configuration item and is not allowed in", async ({ page }) => {
  const remoteRequests: string[] = [];
  page.on("request", (r) => {
    if (r.url().includes("/remotes/configuration/")) remoteRequests.push(r.url());
  });

  await signIn(page, USERS.auditor);
  const menu = page.getByRole("navigation", { name: "Main" });
  await expect(menu).toBeVisible();
  await expect(menu.getByRole("link", { name: "Configuration" })).toHaveCount(0);

  await page.goto("/configuration");
  await expect(page.getByRole("heading", { name: "Not allowed" })).toBeVisible();
  await expect(page.getByText("You do not have access to this module")).toBeVisible();
  expect(remoteRequests).toEqual([]);
});

test("an admin sees the Configuration item", async ({ page }) => {
  await signIn(page, USERS.admin);
  const menu = page.getByRole("navigation", { name: "Main" });
  await menu.getByRole("link", { name: "Configuration" }).click();
  await expect(page.getByRole("heading", { name: "Companies" })).toBeVisible();
});
