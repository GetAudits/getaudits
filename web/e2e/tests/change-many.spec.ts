import { expect, test } from "@playwright/test";
import { apiAs, openFromMenu, seed, signIn, USERS } from "./helpers";

// Feature 032 (US-032-01, US-032-02; AC-032-04): many locations changed from their list, the
// change found again under Past changes, and undone, at desktop and phone width.

for (const [size, viewport] of [
  ["a desktop", { width: 1280, height: 900 }],
  ["a phone", { width: 390, height: 844 }],
] as const) {
  test(`many locations are changed and put back on ${size}`, async ({ page, request }) => {
    test.slow(); // six pages and three records, one after the other
    const admin = await apiAs(request, USERS.admin);
    const run = `Many ${Date.now().toString(36)}`;
    const ids: string[] = [];
    for (const n of [1, 2, 3]) {
      const made = await admin("POST", "/locations", {
        name: `${run} ${n}`,
        companyId: seed().a.companies[0],
        timeZone: "Europe/London",
      });
      expect(made.status, JSON.stringify(made.body)).toBe(201);
      ids.push(made.body.id);
    }
    const zones = async () =>
      Promise.all(ids.map(async (id) => (await admin("GET", `/locations/${id}`)).body.timeZone));

    await page.setViewportSize(viewport);
    await signIn(page, USERS.admin);
    await page.goto("/configuration/locations");
    await page.getByRole("searchbox", { name: "Search locations" }).fill(run);
    // Only the three made here are listed: the search has narrowed the page before it is ticked.
    await expect(page.getByRole("checkbox", { name: /^Choose (?!this page)/ })).toHaveCount(3);
    await page.getByRole("checkbox", { name: "Choose this page" }).check();
    await expect(page.getByText("3 locations chosen")).toBeVisible();
    await page.getByRole("button", { name: "Change", exact: true }).click();

    const dialog = page.getByRole("dialog", { name: "Change 3 locations" });
    await dialog.getByLabel("Time zone").selectOption("Asia/Tokyo");
    await dialog.getByRole("button", { name: "Check the change" }).click();
    await expect(dialog.getByText("Nothing is saved yet")).toBeVisible();
    // The form stays behind this step, so its hidden choices are left out.
    await expect(dialog.getByText("Asia/Tokyo").filter({ visible: true }).first()).toBeVisible();
    expect(await zones()).toEqual(Array(3).fill("Europe/London"));
    await dialog.getByRole("button", { name: "Change 3 locations" }).click();
    await expect(dialog.getByText("3 locations changed.")).toBeVisible();
    // Nothing is wider than the screen while the before and after values show.
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    await dialog.getByRole("button", { name: "Done" }).click();
    expect(await zones()).toEqual(Array(3).fill("Asia/Tokyo"));

    if (size === "a desktop") await openFromMenu(page, "Setup", "Past changes");
    else await page.goto("/configuration/past-changes");
    await expect(page.getByRole("heading", { name: "Past changes", level: 1 })).toBeVisible();
    // The newest change comes first.
    const rowMenu = page.getByRole("button", { name: /^Actions for / }).first();
    await rowMenu.click();
    // An undone change has its own See records button, so only the open menu is used.
    const menu = page.getByRole("list", { name: /^Actions for / });
    await menu.getByRole("button", { name: /^See records of / }).click();
    const records = page.getByRole("dialog");
    await expect(records.getByText(`${run} 1`)).toBeVisible();
    await records.getByRole("button", { name: "Done" }).click();
    await rowMenu.click();
    await menu.getByRole("button", { name: /^Undo / }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Undo the change" }).click();
    await expect(page.getByText("3 locations put back.")).toBeVisible();
    expect(await zones()).toEqual(Array(3).fill("Europe/London"));
  });
}
