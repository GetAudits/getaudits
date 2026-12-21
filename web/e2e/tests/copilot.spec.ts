import { expect, test } from "@playwright/test";
import { ANSWER_TEXT, DRAFT_NAME, DRAFT_QUESTION } from "../stack/copilotScript.mjs";
import { apiAs, servicesAs, signIn, USERS } from "./helpers";

// Feature 010 (T13): Copilot on the local stack with the scripted model (stack/copilotScript.mjs);
// nothing calls a real model. Tenant a's administrator turns AI on, creates a checklist with AI
// that opens in the builder labelled AI draft, and asks Copilot a figures question. AI is turned
// off again afterwards, so the other specs see tenant a as before.

test.afterAll(async ({ request }) => {
  const call = await servicesAs(request, USERS.admin);
  const off = await call("copilot", "PUT", "/ai-settings", { enabled: false });
  expect(off.status).toBe(200);
  // Wait for the platform to hear of it too, so the next spec sees tenant a as before.
  const platform = await apiAs(request, USERS.admin);
  await expect
    .poll(async () => ((await platform("GET", "/me")).body.entitlement as { flags: { ai?: boolean } }).flags.ai, { timeout: 20_000 })
    .not.toBe(true);
});

test("an administrator turns AI on, drafts a checklist with AI and asks Copilot about figures", async ({ page, request }) => {
  const run = Date.now().toString(36);
  const call = await servicesAs(request, USERS.admin);

  // AC-010-01: while AI is off the AI buttons do not show and the API answers ai_disabled.
  await signIn(page, USERS.admin);
  await page.goto("/forms");
  await expect(page.getByRole("button", { name: "Start from scratch" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Create with AI" })).toHaveCount(0);
  const refused = await call("copilot", "POST", "/drafts", { description: "A weekly fire safety walk for a small office" });
  expect(refused.status).toBe(403);
  expect(refused.body.error.code).toBe("ai_disabled");

  // FR-010-02: Copilot opens AI settings for the administrator; accepting the notice turns AI on.
  await page.goto("/copilot");
  await expect(page).toHaveURL(/\/copilot\/settings$/);
  await page.getByRole("button", { name: "Turn on AI features" }).click();
  const notice = page.getByRole("dialog", { name: "Turn on AI features" });
  await expect(notice.getByRole("button", { name: "Turn on", exact: true })).toBeDisabled();
  await notice.getByRole("checkbox", { name: "I have read the notice and accept it for our organisation" }).check();
  await notice.getByRole("button", { name: "Turn on", exact: true }).click();
  await expect(page.getByRole("button", { name: "Turn off AI features" })).toBeVisible();
  const settings = await call("copilot", "GET", "/ai-settings");
  expect(settings.body.enabled).toBe(true);
  expect(settings.body.acceptedBy).toBeTruthy();
  // The platform learns of the switch from the copilot service's event (relay, then the platform
  // consumer), so the menu flag in /me follows within a few seconds.
  const platform = await apiAs(request, USERS.admin);
  await expect
    .poll(async () => ((await platform("GET", "/me")).body.entitlement as { flags: { ai?: boolean } }).flags.ai, { timeout: 20_000 })
    .toBe(true);

  // AC-010-02: Create with AI drafts a checklist; Use this draft opens it labelled AI draft.
  await page.goto("/forms");
  await page.getByRole("button", { name: "Create with AI" }).click();
  const ask = page.getByRole("dialog", { name: "Create with AI" });
  await ask.getByRole("textbox", { name: /^Describe the checklist/ }).fill("A weekly fire safety walk for a small office, 15 questions");
  await ask.getByRole("button", { name: "Generate" }).click();
  const preview = page.getByRole("dialog", { name: `Preview: ${DRAFT_NAME}` });
  await expect(preview).toContainText("AI draft.");
  await expect(preview).toContainText(DRAFT_QUESTION);
  await preview.getByRole("button", { name: "Use this draft" }).click();
  const details = page.getByRole("dialog", { name: "Use this draft" });
  const name = `${DRAFT_NAME} ${run}`;
  await details.getByRole("textbox", { name: /^Name/ }).fill(name);
  await details.getByRole("button", { name: "Create and open" }).click();
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible({ timeout: 25_000 });
  await expect(page.getByText("AI draft", { exact: true })).toBeVisible();
  await expect(page.getByText(DRAFT_QUESTION)).toBeVisible();

  // The label clears once the author saves an edit.
  await page.getByRole("button", { name: "Add question to Exits" }).click();
  await page.getByRole("dialog", { name: "Add a question to Exits" }).getByRole("button", { name: /^Single choice/ }).click();
  const question = page.getByRole("dialog", { name: "Add Single choice question" });
  await question.getByRole("textbox", { name: /^Question/ }).fill("Is the assembly point signed?");
  await question.getByRole("combobox", { name: "Answer preset" }).selectOption({ label: "Yes / No / N/A" });
  await question.getByRole("button", { name: "Use preset" }).click();
  await question.getByRole("button", { name: "Save question" }).click();
  await expect(page.getByRole("status", { name: "Save status" })).toHaveText("Saved");
  await expect(page.getByText("AI draft", { exact: true })).toHaveCount(0);

  // AC-010-04, 09: Copilot reads figures with the person's access and links to them; the answer
  // is written into a live region that screen readers announce.
  await page.goto("/copilot");
  await expect(page.getByRole("heading", { level: 1, name: "How can I help you today?" })).toBeVisible();
  await page.getByRole("textbox", { name: /^Ask about your audits, actions and schedules/ }).fill("Which locations scored lowest in the last 30 days?");
  await page.getByRole("button", { name: "Send" }).click();
  const conversation = page.getByRole("log", { name: "Conversation" });
  await expect(conversation).toContainText(ANSWER_TEXT);
  await expect(conversation).toContainText("AI draft. Check it before you rely on it.");
  const figures = conversation.getByRole("link", { name: /^Audit results by location/ });
  await expect(figures).toBeVisible();
  await figures.click();
  await expect(page).toHaveURL(/\/analytics\/summary\?groupBy=location/);

  // FR-010-12: the conversation is kept and listed by its question.
  await page.goto("/copilot");
  await expect(page.getByRole("navigation", { name: "Conversations" })).toContainText("Which locations scored lowest in the last 30 days?");
});
