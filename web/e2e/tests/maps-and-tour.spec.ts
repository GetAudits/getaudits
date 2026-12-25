import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { publishedChecklist, signIn, USERS } from "./helpers";

// Features 028 (maps that show how things connect) and 030 (a tour of each screen).

const run = Date.now().toString(36);
const PHONE = { width: 390, height: 844 };

/** The open screen has no accessibility faults and does not scroll sideways, on a phone too. */
async function soundAtBothSizes(page: Page) {
  const desktop = page.viewportSize()!;
  for (const size of [desktop, PHONE]) {
    await page.setViewportSize(size);
    const found = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
    expect(found.violations.map((v) => `${v.id}: ${v.nodes[0]?.target.join(" ")}`)).toEqual([]);
    const sideways = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(sideways, `sideways scrolling at ${size.width}`).toBeLessThanOrEqual(0);
  }
  await page.setViewportSize(desktop);
}

test("a checklist's logic and where it is used are drawn as maps (AC-028-02, 05)", async ({ page }) => {
  const name = `E2E Map ${run}`;
  await signIn(page, USERS.admin);
  await publishedChecklist(page, name);
  await page.goto("/forms");
  await page.getByRole("button", { name: `Actions for ${name}` }).first().click();
  await page.getByRole("button", { name: "Where it is used" }).click();
  await expect(page.getByRole("heading", { level: 1, name: `Where ${name} is used` })).toBeVisible();
  // Every service answered, through the gateway: a failed one would say "Could not load".
  for (const none of ["schedule", "group audit", "approval workflow", "report email", "action rule"]) {
    await expect(page.getByRole("button", { name: new RegExp(`^No ${none}`) })).toBeVisible({ timeout: 20_000 });
  }
  await page.getByRole("button", { name: /^No schedule/ }).click();
  await expect(page.getByRole("link", { name: "Add a schedule" })).toBeVisible();
  await soundAtBothSizes(page);
});

test("an approval workflow can be read and changed as a map (AC-028-01)", async ({ page }) => {
  await signIn(page, USERS.admin);
  await page.goto("/workflows/new?kind=audit");
  await page.getByLabel(/^Name/).fill(`E2E Map workflow ${run}`);
  await page.getByRole("button", { name: "Map", exact: true }).click();
  await expect(page.getByRole("region", { name: "Details" })).toBeVisible();
  await soundAtBothSizes(page);
  await page.getByRole("button", { name: "Form", exact: true }).click();
  await expect(page.getByLabel(/^Name/)).toHaveValue(`E2E Map workflow ${run}`);
});

test("the places hierarchy can be shown as a chart (AC-028-06)", async ({ page }) => {
  await signIn(page, USERS.admin);
  await page.goto("/configuration/hierarchy");
  await page.getByRole("button", { name: "Chart", exact: true }).click();
  await soundAtBothSizes(page);
});

test("a screen explains itself on the first visit only (AC-030-01, 02)", async ({ page }) => {
  // The tour leaves a browser driven by a test alone; this test is the exception.
  await page.addInitScript(() => Object.defineProperty(Navigator.prototype, "webdriver", { get: () => false }));
  await signIn(page, USERS.auditor);
  await page.goto("/audits");
  const card = page.getByRole("dialog");
  await expect(card).toBeVisible({ timeout: 20_000 });
  await soundAtBothSizes(page);
  await card.getByRole("button", { name: "Next" }).click();
  await card.getByRole("button", { name: "Back" }).click();
  await page.keyboard.press("Escape");
  await expect(card).toBeHidden();

  await page.reload();
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await page.waitForTimeout(3000);
  await expect(card).toBeHidden();

  await page.getByRole("button", { name: "Account" }).click();
  await page.getByRole("button", { name: "Show me this screen" }).click();
  await expect(card).toBeVisible();
  await card.getByRole("button", { name: "Close the tour" }).click();
  await expect(card).toBeHidden();
});
