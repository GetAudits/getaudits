import { expect, test } from "@playwright/test";
import { publishedChecklist, seed, servicesAs, signIn, USERS, type ServiceCall } from "./helpers";

// Feature 015 (T6): the Brief through the gateway. Signing in lands on it (AC-015-01); an audit
// the user started and left shows under "Audits to finish" and opens (AC-015-02), which proves
// the analytics service reaches the audits internal function.

const run = Date.now().toString(36);
const CHECKLIST = `E2E Brief check ${run}`;
const SITE = "Site One A";
const SLOW = { timeout: 45_000 };

// eslint-disable-next-line @typescript-eslint/no-explicit-any -- API JSON, checked by the assertions
type Json = Record<string, any>;

const ok = (res: { status: number; body: unknown }, expected = 200) =>
  expect(res.status, JSON.stringify(res.body)).toBe(expected);

/** The first object under `value` for which `match` is true. */
function find(value: unknown, match: (o: Json) => boolean): Json | undefined {
  if (Array.isArray(value)) {
    for (const item of value) {
      const hit = find(item, match);
      if (hit) return hit;
    }
  } else if (value && typeof value === "object") {
    if (match(value as Json)) return value as Json;
    for (const item of Object.values(value)) {
      const hit = find(item, match);
      if (hit) return hit;
    }
  }
  return undefined;
}

/** Starts an audit of the checklist at the site and leaves it in progress; returns its id. */
async function unfinishedAudit(call: ServiceCall, name: string): Promise<string> {
  let checklistId = "";
  await expect(async () => {
    const res = await call("audits", "GET", "/checklists/startable");
    ok(res);
    const found = (res.body as Json[]).find((c) => c.name === name);
    expect(found, `${name} not startable yet`).toBeTruthy();
    checklistId = found!.id;
  }).toPass(SLOW);
  const companyId = seed().a.companies[0]!;
  const me = await call("platform", "GET", "/me");
  ok(me);
  const company = find(me.body, (o) => o.id === companyId && typeof o.name === "string")!;
  const picks = await call("platform", "GET", `/audit-picks?companyId=${companyId}`);
  ok(picks);
  const site = find(picks.body, (o) => o.name === SITE && typeof o.timeZone === "string")!;
  const started = await call("audits", "POST", "/audits", {
    companyId,
    companyName: company.name,
    location: { id: site.id, name: site.name, code: site.code, timeZone: site.timeZone },
    checklistId,
  });
  ok(started, 201);
  return (started.body as Json).id as string;
}

test.describe.configure({ timeout: 180_000 });

test("signing in lands on the Brief, and an unfinished audit opens from it (AC-015-01, 02)", async ({ page, request }) => {
  await signIn(page, USERS.admin);
  // Get started (008) comes first once per session when the tenant still needs it; after it,
  // and on every later landing, the Brief opens.
  await page.goto("/");
  await expect(page).toHaveURL(/\/analytics\/brief$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(/^Good (morning|afternoon|evening)/);
  await expect(page.getByRole("region", { name: "The position" })).toBeVisible();

  await publishedChecklist(page, CHECKLIST);
  const call = await servicesAs(request, USERS.admin);
  const auditId = await unfinishedAudit(call, CHECKLIST);

  await page.goto("/");
  await expect(page).toHaveURL(/\/analytics\/brief$/);
  const toFinish = page.getByRole("list", { name: "Audits to finish" });
  const link = toFinish.getByRole("link", { name: `${CHECKLIST} at ${SITE}` });
  await expect(link).toBeVisible();
  await link.click();
  await expect(page).toHaveURL(new RegExp(`/audits/${auditId}$`));
});
