import { expect, test } from "@playwright/test";
import { apiAs, signIn, USERS } from "./helpers";

// Feature 009 (T17; FR-009-18, FR-009-20, FR-009-21; AC-009-13): the Governance page and the audit
// trail through the gateway. Saving a date format changes how every screen writes dates once the
// session reloads, and the change shows in the audit trail with the fields it touched. The
// settings go back to their defaults afterwards: the suite runs on one tenant, one test at a time.

const SLOW = { timeout: 60_000 };

test.afterEach(async ({ request }) => {
  const platform = await apiAs(request, USERS.admin);
  const res = await platform("POST", "/governance/reset");
  expect(res.status, JSON.stringify(res.body)).toBe(200);
});

test("a saved date format shows on every date, and the change is in the audit trail (FR-009-20, FR-009-21)", async ({
  page,
}) => {
  await signIn(page, USERS.admin);
  await page.goto("/configuration/governance");
  await expect(page.getByRole("heading", { name: "Governance" })).toBeVisible();
  const form = page.getByRole("form", { name: "Governance settings" });
  await form.getByLabel("Date format").selectOption("YYYY-MM-DD");
  await form.getByLabel("Capture location when an audit starts").selectOption("optional");
  // Wait for the save itself: the button is disabled while it is in flight too, and a reload
  // then would cancel it.
  const saved = page.waitForResponse((r) => r.url().endsWith("/api/platform/governance") && r.request().method() === "PUT");
  await form.getByRole("button", { name: "Save" }).click();
  expect((await saved).status()).toBe(200);
  await expect(page.getByText(/^Last saved /)).toBeVisible();

  // The session carries the format; after a reload every kit date uses it.
  await page.reload();
  await expect(page.getByText(/^Last saved \d{4}-\d{2}-\d{2}, \d{2}:\d{2}/)).toBeVisible(SLOW);

  await page.goto("/configuration/audit-trail");
  await expect(page.getByRole("heading", { name: "Audit trail" })).toBeVisible();
  const filters = page.getByRole("search", { name: "Audit trail filters" });
  // 014: each filter is a button that opens its field.
  await filters.getByRole("button", { name: /^Module(:|$)/ }).click();
  await filters.getByRole("combobox", { name: "Module" }).selectOption({ label: "Configuration" });
  await filters.getByRole("button", { name: /^More filters/ }).click();
  await filters.getByRole("button", { name: /^Record type(:|$)/ }).click();
  await page.getByRole("combobox", { name: "Record type" }).selectOption({ label: "Governance" });
  // The first Done closes the field, the last one the side panel.
  await page.getByRole("button", { name: "Done" }).last().click();
  const table = page.getByRole("table", { name: "Audit trail" });
  // The platform writes its own trail row in the same transaction; no event delay here.
  const row = table.getByRole("row").filter({ hasText: "Update" }).first();
  await expect(row).toBeVisible(SLOW);
  await expect(row).toContainText("Configuration");
  await expect(row).toContainText(/date format/i);
  await expect(row.locator('td[data-label="When"]')).toHaveText(/^\d{4}-\d{2}-\d{2}, \d{2}:\d{2}/);

  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export CSV" }).click();
  expect((await download).suggestedFilename()).toMatch(/\.csv$/);
});
