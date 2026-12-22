import { expect, test, type Page } from "@playwright/test";
import { signIn, USERS } from "./helpers";

// AC-014-04: given a list with filters, when the user sets two filters, then two chips show,
// removing one clears that filter only, "Clear all" clears both, and the list updates each time.

async function listed(page: Page, path: string): Promise<string[]> {
  const response = await page.waitForResponse((r) => new URL(r.url()).pathname === path && r.request().method() === "GET");
  return [...new URL(response.url()).searchParams.keys()];
}

async function chooseStatus(page: Page, label: string): Promise<void> {
  const filters = page.getByRole("search", { name: "Filters" });
  await filters.getByRole("button", { name: /^Status(:|$)/ }).click();
  await filters.getByRole("combobox", { name: "Status" }).selectOption({ label });
  await filters.getByRole("button", { name: "Done" }).first().click();
  await expect(filters.getByRole("button", { name: `Status: ${label}` })).toBeVisible();
}

test("audits list: two filters give two chips, one removes alone, Clear all clears both", async ({ page }) => {
  await signIn(page, USERS.admin);
  await page.goto("/audits");
  await expect(page.getByRole("table", { name: "Audits" })).toBeVisible();
  const filters = page.getByRole("search", { name: "Filters" });
  const chips = filters.getByRole("list", { name: "Applied filters" });

  let query = listed(page, "/api/audits/audits");
  await chooseStatus(page, "Submitted");
  expect(await query).toContain("status");

  query = listed(page, "/api/audits/audits");
  await filters.getByRole("button", { name: "More filters" }).click();
  await page.getByRole("spinbutton", { name: "Score from (%)" }).fill("50");
  expect(await query).toContain("scoreMin");
  await page.getByRole("button", { name: "Done" }).last().click();
  await expect(chips.getByRole("listitem")).toHaveText(["Status: Submitted", "Score from 50%"]);

  query = listed(page, "/api/audits/audits");
  await chips.getByRole("button", { name: "Remove filter Status: Submitted" }).click();
  const afterRemove = await query;
  expect(afterRemove).not.toContain("status");
  expect(afterRemove).toContain("scoreMin");
  await expect(chips.getByRole("listitem")).toHaveText(["Score from 50%"]);

  await chooseStatus(page, "In progress");
  query = listed(page, "/api/audits/audits");
  await filters.getByRole("button", { name: "Clear all" }).click();
  const cleared = await query;
  expect(cleared).not.toContain("status");
  expect(cleared).not.toContain("scoreMin");
  await expect(chips).toHaveCount(0);
});

test("actions list: two filters give two chips, one removes alone, Clear all clears both", async ({ page }) => {
  await signIn(page, USERS.admin);
  await page.goto("/actions");
  await expect(page.getByRole("table", { name: "Actions" })).toBeVisible();
  const filters = page.getByRole("search", { name: "Filters" });
  const chips = filters.getByRole("list", { name: "Applied filters" });

  let query = listed(page, "/api/actions/actions");
  await chooseStatus(page, "Closed");
  expect(await query).toContain("status");

  query = listed(page, "/api/actions/actions");
  await filters.getByRole("button", { name: "More filters" }).click();
  await page.getByRole("combobox", { name: "Source" }).selectOption({ label: "Audit" });
  expect(await query).toContain("source");
  await page.getByRole("button", { name: "Done" }).last().click();
  await expect(chips.getByRole("listitem")).toHaveText(["Status: Closed", "Source: Audit"]);

  query = listed(page, "/api/actions/actions");
  await chips.getByRole("button", { name: "Remove filter Source: Audit" }).click();
  const afterRemove = await query;
  expect(afterRemove).not.toContain("source");
  expect(afterRemove).toContain("status");
  await expect(chips.getByRole("listitem")).toHaveText(["Status: Closed"]);

  await page.getByRole("button", { name: "More filters" }).click();
  await page.getByRole("combobox", { name: "Source" }).selectOption({ label: "Ad hoc" });
  await page.getByRole("button", { name: "Done" }).last().click();
  query = listed(page, "/api/actions/actions");
  await filters.getByRole("button", { name: "Clear all" }).click();
  const cleared = await query;
  expect(cleared).not.toContain("status");
  expect(cleared).not.toContain("source");
  await expect(chips).toHaveCount(0);
});
