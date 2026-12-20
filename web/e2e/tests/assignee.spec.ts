import { expect, test, type Page } from "@playwright/test";
import { mails, seed, servicesAs, USERS } from "./helpers";

// Feature 006 (T30), AC-006-05: a third-party assignee signs in on the public assignee page with
// a 6-digit code sent to their email. Five wrong codes lock the code; a new code opens only
// their own actions.

const run = Date.now().toString(36);
const EMAIL = `contractor-${run}@example.test`;
const TITLE = `E2E Fix the gate ${run}`;
const SLOW = { timeout: 30_000 };

/** The newest code emailed to the address after `since` mails. */
async function codeFor(email: string, since: number): Promise<string> {
  let code = "";
  await expect
    .poll(
      () => {
        const sent = mails()
          .slice(since)
          .filter((m) => m.to === email && /\b\d{6}\b/.test(m.text));
        code = sent.length ? /\b(\d{6})\b/.exec(sent[sent.length - 1]!.text)![1]! : "";
        return code;
      },
      SLOW,
    )
    .not.toBe("");
  return code;
}

async function signInWith(page: Page, code: string): Promise<void> {
  await page.getByLabel("Code").fill(code);
  await page.getByRole("button", { name: "Sign in" }).click();
}

test("a third party signs in with an emailed code and sees only their actions", async ({ page, request }) => {
  test.setTimeout(120_000);
  const admin = await servicesAs(request, USERS.admin);
  // Ad hoc actions follow the default configuration; this one lets people outside the product
  // be assignees (independent actions).
  const configuration = await admin("actions", "POST", "/configurations", {
    name: `E2E third parties ${run}`,
    actionType: "Corrective",
    settings: {
      usePriority: true,
      includeDueDate: true,
      priorityChoices: [
        { id: "normal", label: "Normal", color: "#175cd3", dueInUnit: "days", dueInValue: 7, isDefault: true },
      ],
      assignmentRules: { allowIndependentActions: true },
    },
  });
  ok(configuration, 201);
  ok(await admin("actions", "POST", `/configurations/${configuration.body.id}/make-default`));
  const raised = await admin("actions", "POST", "/actions", {
    source: "ad_hoc",
    title: TITLE,
    locationId: seed().a.locations[0],
    assignees: [{ name: "Pat Contractor", email: EMAIL }],
  });
  expect(raised.status, JSON.stringify(raised.body)).toBe(201);

  await page.goto(`/assignee?tenant=${seed().a.tenant_id}`);
  await page.getByLabel("Email").fill(EMAIL);
  let since = mails().length;
  await page.getByRole("button", { name: "Send code" }).click();
  const first = await codeFor(EMAIL, since);

  // Five wrong codes lock it: the right one is then refused too.
  const wrong = first === "000000" ? "111111" : "000000";
  for (let i = 0; i < 5; i += 1) {
    await signInWith(page, wrong);
    await expect(page.getByText(/The code is wrong or has expired/)).toBeVisible();
  }
  await signInWith(page, first);
  await expect(page.getByText(/The code is wrong or has expired/)).toBeVisible();
  await expect(page.getByRole("heading", { name: "My actions" })).toHaveCount(0);

  // A new code within 10 minutes opens their actions, and only theirs.
  since = mails().length;
  await page.getByRole("button", { name: "Send a new code" }).click();
  const second = await codeFor(EMAIL, since);
  await signInWith(page, second);
  await expect(page.getByRole("heading", { name: "My actions" })).toBeVisible(SLOW);
  await expect(page.getByText(TITLE)).toBeVisible();
  await expect(page.locator(".ga-assignee__item")).toHaveCount(1);
});

function ok(res: { status: number; body: unknown }, expected = 200) {
  expect(res.status, JSON.stringify(res.body)).toBe(expected);
}
