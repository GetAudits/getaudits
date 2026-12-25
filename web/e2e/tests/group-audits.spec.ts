import { expect, test, type Page } from "@playwright/test";
import { addYesNoQuestion, createChecklist, signIn, USERS } from "./helpers";

// Feature 009 (T22; FR-009-25 to 28; AC-009-11): people seen and group audits through the
// gateway. An admin publishes two checklists, one asking for the person seen, adds a person seen
// and a group of both checklists, then starts the group at a site: one audit per checklist,
// linked by the group, with the person recorded on the checklist that asks.

const run = Date.now().toString(36);
const ASKS = `E2E Room check ${run}`;
const PLAIN = `E2E Store check ${run}`;
const PERSON = `E2E Resident ${run}`;
const GROUP = `E2E Morning round ${run}`;
const SITE = "Site One A";
const SLOW = { timeout: 30_000 };

/** Creates a checklist with one question, sets its person seen question, and publishes it. */
async function publish(page: Page, name: string, personSeen: "Do not ask" | "Ask, required"): Promise<void> {
  await createChecklist(page, name);
  await addYesNoQuestion(page, "Is the area safe?");
  await page.getByRole("tab", { name: "Settings" }).click();
  await page.getByRole("combobox", { name: /Person seen/ }).selectOption({ label: personSeen });
  await expect(page.getByRole("status", { name: "Save status" })).toHaveText("Saved", SLOW);
  await page.getByRole("button", { name: "Publish" }).click();
  await expect(page.getByText("Version 1 published.")).toBeVisible(SLOW);
}

test("a group audit starts one audit per checklist, with the person seen where asked (FR-009-25 to 28)", async ({ page }) => {
  test.setTimeout(180_000);
  await signIn(page, USERS.admin);
  await publish(page, ASKS, "Ask, required");
  await publish(page, PLAIN, "Do not ask");

  // People seen (FR-009-25): all locations.
  await page.goto("/configuration/people-seen");
  await expect(page.getByRole("heading", { name: "People seen" })).toBeVisible(SLOW);
  await page.getByRole("button", { name: "Add person" }).click();
  const personDialog = page.getByRole("dialog", { name: "Add person seen" });
  await personDialog.getByRole("textbox", { name: /^Name/ }).fill(PERSON);
  await personDialog.getByRole("textbox", { name: /^Role/ }).fill("Resident");
  await personDialog.getByRole("button", { name: "Add person" }).click();
  await expect(personDialog).toBeHidden();
  await expect(page.getByRole("table", { name: "People seen" }).getByRole("row").filter({ hasText: PERSON })).toBeVisible(SLOW);

  // Group audits (FR-009-27): the two checklists, the one that asks first.
  await page.goto("/configuration/group-audits");
  await expect(page.getByRole("heading", { name: "Group audits" })).toBeVisible(SLOW);
  await page.getByRole("button", { name: "Add group audit" }).click();
  const groupDialog = page.getByRole("dialog", { name: "Add group audit" });
  await groupDialog.getByRole("textbox", { name: /^Name/ }).fill(GROUP);
  const search = groupDialog.getByRole("searchbox", { name: "Search published checklists" });
  for (const name of [ASKS, PLAIN]) {
    await search.fill(name);
    await search.press("Enter");
    await groupDialog.getByRole("button", { name: `Add ${name}` }).click(SLOW);
  }
  await groupDialog.getByRole("button", { name: "Create group audit" }).click();
  await expect(groupDialog).toBeHidden(SLOW);
  const groupRow = page.getByRole("table", { name: "Group audits" }).getByRole("row").filter({ hasText: GROUP });
  await expect(groupRow).toContainText(`${ASKS}, ${PLAIN}`, SLOW);

  // Start the group at the site (FR-009-28).
  await page.goto("/audits/start");
  await page.getByRole("link", { name: "Start a group audit" }).click();
  await expect(page.getByRole("heading", { name: "Start a group audit" })).toBeVisible(SLOW);
  const location = page.getByRole("combobox", { name: /^Location/ });
  await location.selectOption({ label: (await location.locator("option", { hasText: SITE }).first().textContent()) ?? SITE });
  await page.getByRole("combobox", { name: /^Group audit/ }).selectOption({ label: GROUP }, SLOW);
  await expect(page.getByRole("group", { name: "Checklists in this group" }).getByRole("listitem")).toHaveText([ASKS, PLAIN]);
  // The first checklist requires the person seen: Start says so until one is chosen.
  await page.getByRole("button", { name: "Start group audit" }).click();
  await expect(page.getByText("Choose the person seen").first()).toBeVisible();
  await page.getByRole("combobox", { name: /^Person seen/ }).selectOption({ label: `${PERSON} (Resident)` });
  await page.getByRole("button", { name: "Start group audit" }).click();

  await expect(page.getByRole("heading", { name: GROUP })).toBeVisible(SLOW);
  const audits = page.getByRole("table", { name: "Audits in this group" });
  await expect(audits.getByRole("row")).toHaveCount(3);
  await expect(audits.getByRole("row").nth(1)).toContainText(ASKS);
  await expect(audits.getByRole("row").nth(1)).toContainText("In progress");
  await expect(audits.getByRole("row").nth(2)).toContainText(PLAIN);
  await expect(page.getByText("0 of 2 submitted")).toBeVisible();

  // Each audit is its own: the one that asks records the person, the other does not.
  await audits.getByRole("link", { name: ASKS }).click();
  await expect(page.getByRole("heading", { name: new RegExp(ASKS) })).toBeVisible(SLOW);
  await expect(page.getByText(PERSON)).toBeVisible();
  await page.getByRole("link", { name: GROUP }).click();
  await audits.getByRole("link", { name: PLAIN }).click();
  await expect(page.getByRole("heading", { name: new RegExp(PLAIN) })).toBeVisible(SLOW);
  await expect(page.getByText("Person seen:")).toHaveCount(0);
  await expect(page.getByRole("link", { name: GROUP })).toBeVisible();
});
