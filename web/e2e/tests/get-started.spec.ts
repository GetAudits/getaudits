import { expect, test } from "@playwright/test";
import { mails, signIn } from "./helpers";

// Feature 008 (T13): get started and the template library, through the gateway, on tenant "c",
// which no other spec touches (local-stack.py prepare): the other specs publish checklists,
// and a first publish finishes a tenant's get started.

const OWNER = "e2e-c-admin";
const SUPPORT = "support@getaudits.test"; // tools/local-stack.py SUPPORT_EMAIL

test("a new tenant's owner gets started from a template and asks for one to be built", async ({ page, browser }) => {
  const run = Date.now().toString(36);

  // AC-008-01 and FR-033-08: the first sign in asks for the team once, then opens get started.
  await signIn(page, OWNER);
  await expect(page.getByRole("heading", { level: 1, name: "Who audits with you?" })).toBeVisible();
  await page.getByRole("link", { name: "Skip for now" }).click();
  await expect(page).toHaveURL(/\/forms\/get-started/);
  await expect(page.getByRole("heading", { level: 1, name: "Set up your first checklist" })).toBeVisible();

  // AC-008-02: the industry step, then only that industry; All industries shows the rest.
  const step = page.getByRole("form", { name: "Select your industry" });
  await step.getByRole("combobox", { name: /Industry/ }).selectOption({ label: "Construction" });
  await step.getByRole("button", { name: "Show templates" }).click();
  await expect(page.getByRole("article", { name: "Scaffold inspection" })).toBeVisible();
  await expect(page.getByRole("article", { name: "Swimming pool safety check" })).toHaveCount(0);
  await expect(page.getByText("5 templates", { exact: true })).toBeAttached();
  await page.getByRole("group", { name: "Industry" }).getByRole("button", { name: "All industries" }).click();
  // FR-008-09: 21 industries with 5 templates each.
  await expect(page.getByText("105 templates", { exact: true })).toBeAttached();

  // AC-008-05: Build it for me with a PDF and notes; a reference, My requests, one support email.
  await page.getByRole("group", { name: "Ways to get started" }).getByRole("button", { name: "Build it for me" }).click();
  await page.getByLabel(/Your checklist file/).setInputFiles({
    name: "kitchen.pdf",
    mimeType: "application/pdf",
    buffer: Buffer.from(`%PDF-1.4\n% e2e ${run}\n%%EOF\n`),
  });
  await page.getByRole("textbox", { name: /Notes/ }).fill(`Our paper kitchen check ${run}`);
  await page.getByRole("button", { name: "Submit now" }).click();
  const sent = page.getByRole("region", { name: "Request sent" });
  await expect(sent).toContainText(/Your reference is REQ-\d{6}/);
  const reference = (await sent.textContent())!.match(/REQ-\d{6}/)![0];
  await sent.getByRole("link", { name: "My requests" }).click();
  const row = page.getByRole("row", { name: new RegExp(reference) });
  await expect(row).toContainText("Received");
  await expect(row).toContainText("kitchen.pdf");
  await expect
    .poll(() => mails().filter((m) => m.to === SUPPORT && m.subject.includes(reference)).length)
    .toBe(1);

  // AC-008-03: a template's preview and its sample report with a table of section scores.
  await page.goto("/forms/templates?industry=construction");
  // AC-008-10: quick look shows the questions beside the list, and closing it stays there.
  await page.getByRole("button", { name: "Quick look at Scaffold inspection" }).click();
  const look = page.getByRole("dialog", { name: "Scaffold inspection" });
  await expect(look.getByText("Are base plates and sole boards on firm, level ground?")).toBeVisible();
  await expect(look.getByRole("button", { name: "Use this template" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(look).toHaveCount(0);
  await page.getByRole("link", { name: "Scaffold inspection" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Scaffold inspection" })).toBeVisible();
  await expect(page.getByText("Are base plates and sole boards on firm, level ground?")).toBeVisible();
  // On a phone the action rides at the bottom of the screen, not of the page (008 T14).
  const desktop = page.viewportSize()!;
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByRole("button", { name: "Use this template" })).toBeInViewport();
  await page.setViewportSize(desktop);
  await page.getByRole("tab", { name: "Sample report" }).click();
  await expect(page.getByRole("heading", { name: /^Score: / })).toBeVisible();
  await expect(page.getByRole("table")).toContainText("Platforms");
  await expect(page.getByRole("heading", { name: "Failed answers" })).toBeVisible();

  // AC-008-04: use it with a new name; the builder opens on a draft with the template's questions.
  const name = `E2E Scaffold ${run}`;
  await page.getByRole("button", { name: "Use this template" }).click();
  const dialog = page.getByRole("dialog", { name: "Use this template" });
  await dialog.getByRole("textbox", { name: /^Name/ }).fill(name);
  await dialog.getByRole("button", { name: "Create and open" }).click();
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible({ timeout: 25_000 });
  await expect(page.getByText("Are guard rails and toe boards fitted on every open edge?")).toBeVisible();
  await expect(page.getByText("Draft", { exact: true })).toBeVisible();

  // AC-008-01: using a template finished get started, so a new session goes straight home;
  // the menu still offers it.
  const later = await browser.newContext();
  const again = await later.newPage();
  await signIn(again, OWNER);
  await expect(again).not.toHaveURL(/\/forms\/get-started/);
  await again.goto("/forms");
  // The side menu holds the module pages (017): Forms opens to them on a forms page.
  await expect(again.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Get started" })).toBeVisible();
  await later.close();
});
