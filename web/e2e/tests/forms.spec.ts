import { expect, test, type Page } from "@playwright/test";
import { apiAs, invite, signIn, USERS } from "./helpers";

// Feature 003 (T17): the forms remote, the forms service and the platform's access grants work
// together through the gateway, as CloudFront routes them in AWS.

const unique = (label: string) => `${label} ${Date.now().toString(36)}`;

async function createChecklist(page: Page, name: string): Promise<void> {
  await page.goto("/forms");
  await page.getByRole("button", { name: "Start from scratch" }).click();
  const dialog = page.getByRole("dialog", { name: "New checklist" });
  await dialog.getByRole("textbox", { name: /^Name/ }).fill(name);
  await dialog.getByRole("button", { name: "Create and open" }).click();
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
}

async function addYesNoQuestion(page: Page, text: string): Promise<void> {
  await page.getByRole("button", { name: "Add question to Section 1" }).click();
  await page.getByRole("dialog", { name: "Add a question to Section 1" }).getByRole("button", { name: /^Single choice/ }).click();
  const dialog = page.getByRole("dialog", { name: "Add Single choice question" });
  await dialog.getByRole("textbox", { name: /^Question/ }).fill(text);
  await dialog.getByRole("combobox", { name: "Answer preset" }).selectOption({ label: "Yes / No / N/A" });
  await dialog.getByRole("button", { name: "Use preset" }).click();
  await dialog.getByRole("button", { name: "Save question" }).click();
  await expect(dialog).toBeHidden();
}

const saved = (page: Page) => expect(page.getByRole("status", { name: "Save status" })).toHaveText("Saved");

// AC-003-01, AC-003-02, AC-003-03.
test("an administrator builds, publishes and then changes a checklist", async ({ page }) => {
  const name = unique("E2E Kitchen");
  await signIn(page, USERS.admin);
  await page.getByRole("link", { name: "Forms" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Template builder" })).toBeVisible();

  // AC-003-01: a new checklist opens in the builder on its draft and is listed as Draft.
  await createChecklist(page, name);
  await expect(page.getByText("Draft", { exact: true })).toBeVisible();
  // The remote's own stylesheet loaded from its version folder: the builder is a grid.
  await expect(page.locator(".ga-builder__layout")).toHaveCSS("display", "grid");

  // AC-003-02: one Yes / No / N/A question with scores 1, 0 and N/A, then publish.
  await addYesNoQuestion(page, "Is the floor clean?");
  await saved(page);
  await page.getByRole("button", { name: "Publish" }).click();
  await expect(page.getByText("Version 1 published.")).toBeVisible();
  await page.getByRole("button", { name: "Version history" }).click();
  const history = page.getByRole("dialog", { name: "Version history" });
  await expect(history.getByRole("listitem")).toHaveCount(1);
  await expect(history.getByRole("listitem")).toContainText("1 question, 1 section, maximum score 1");
  await history.getByRole("button", { name: "Close" }).first().click();

  await page.getByRole("link", { name: "Back to the template builder" }).click();
  const card = page.getByRole("article", { name });
  await expect(card).toContainText("Published");
  await expect(card).toContainText("Version 1");
  await expect(card).toContainText("1 question, 1 section");

  // AC-003-03: editing after publishing starts a draft; version 1 stays as it was.
  await card.getByRole("button", { name: `Actions for ${name}` }).click();
  await page.getByRole("menuitem", { name: "Edit" }).click();
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
  await addYesNoQuestion(page, "Are the bins emptied?");
  await saved(page);
  await expect(page.getByText("Published with changes", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Version history" }).click();
  await expect(page.getByRole("dialog", { name: "Version history" }).getByRole("listitem")).toContainText(
    "1 question, 1 section, maximum score 1",
  );
});

// AC-003-07 (moved to 002 T20): a person whose permission set is limited to one checklist sees
// only that checklist; the selection travels in the access grant to the forms service.
test("a person limited to one checklist sees only that checklist", async ({ page, browser, request }) => {
  const run = Date.now().toString(36);
  const allowed = `E2E Scope allowed ${run}`;
  const hidden = `E2E Scope hidden ${run}`;
  await signIn(page, USERS.admin);
  await createChecklist(page, allowed);
  const allowedId = page.url().split("/").at(-1)!;
  await createChecklist(page, hidden);

  const admin = await apiAs(request, USERS.admin);
  const set = await admin("POST", "/policies", {
    name: `E2E one checklist ${run}`,
    licenceType: "LITE",
    levels: { "feat:checklists": "read" },
    checklistIds: [allowedId],
  });
  expect(set.status, JSON.stringify(set.body)).toBe(201);
  const role = await admin("POST", "/roles", { name: `E2E one checklist ${run}`, policyIds: [set.body.id] });
  expect(role.status, JSON.stringify(role.body)).toBe(201);
  const subject = await invite(admin, role.body.id, "LITE", "onechecklist");

  const context = await browser.newContext();
  const limited = await context.newPage();
  await signIn(limited, subject);
  await limited.goto("/forms/checklists");
  await limited.getByRole("searchbox", { name: "Search checklists" }).fill(`E2E Scope`);
  await limited.getByRole("searchbox", { name: "Search checklists" }).press("Enter");
  const table = limited.getByRole("table", { name: "Checklists" });
  await expect(table.getByText(allowed)).toBeVisible();
  await expect(table.getByText(hidden)).toHaveCount(0);
  await context.close();
});

// Lite users read checklists (feature 003 plan A9): they can open one but not change it.
test("an auditor can read checklists but not build them", async ({ page }) => {
  await signIn(page, USERS.auditor);
  await page.getByRole("link", { name: "Forms" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Template builder" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Start from scratch" })).toHaveCount(0);
});
