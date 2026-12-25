import { expect, test } from "@playwright/test";
import { publishedChecklist, seed, servicesAs, signIn, USERS, type ServiceCall } from "./helpers";

// Feature 009 (T10): the media gallery and media reports through the gateway. An audit with a
// photo is run through the audits API as the audit screens would; at submit the relay carries
// `media.added` to the media consumer, and the gallery lists the photo. The admin finds it with
// the filters, opens it, and makes a media report, which the media consumer turns into a PDF.

const run = Date.now().toString(36);
const CHECKLIST = `E2E Media check ${run}`;
const QUESTION = "Is the area safe?";
const SITE = "Site One A";
const FILE = `door-${run}.png`;
const REPORT = `E2E Media report ${run}`;
const SLOW = { timeout: 30_000 };
const PIXEL = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg==",
  "base64",
);

// eslint-disable-next-line @typescript-eslint/no-explicit-any -- API JSON, checked by the assertions
type Json = Record<string, any>;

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

const ok = (res: { status: number; body: unknown }, expected = 200) =>
  expect(res.status, JSON.stringify(res.body)).toBe(expected);

test("a photo from a submitted audit is in the gallery and goes into a media report", async ({ page, request }) => {
  test.setTimeout(240_000);
  await signIn(page, USERS.admin);
  await publishedChecklist(page, CHECKLIST);
  const admin: ServiceCall = await servicesAs(request, USERS.admin);

  // The checklist once the relay has told the audits service it is published.
  let checklistId = "";
  await expect(async () => {
    const res = await admin("audits", "GET", "/checklists/startable");
    ok(res);
    const found = (res.body as Json[]).find((c) => c.name === CHECKLIST);
    expect(found, `${CHECKLIST} not startable yet`).toBeTruthy();
    checklistId = found!.id;
  }).toPass({ timeout: 45_000 });

  // An audit at the site, answered "No" with a photo on the question, then submitted.
  const companyId = seed().a.companies[0]!;
  const me = await admin("platform", "GET", "/me");
  ok(me);
  const company = find(me.body, (o) => o.id === companyId && typeof o.name === "string")!;
  const picks = await admin("platform", "GET", `/audit-picks?companyId=${companyId}`);
  ok(picks);
  const site = find(picks.body, (o) => o.name === SITE && typeof o.timeZone === "string")!;
  const started = await admin("audits", "POST", "/audits", {
    companyId,
    companyName: company.name,
    location: { id: site.id, name: site.name, code: site.code, timeZone: site.timeZone },
    checklistId,
  });
  ok(started, 201);
  const audit = started.body as Json;
  const question = find(audit, (o) => o.text === QUESTION && Array.isArray(o.options))!;
  const no = (question.options as Json[]).find((o) => o.label === "No")!;
  ok(await admin("audits", "PUT", `/audits/${audit.id}/answers`, { baseRevision: audit.revision, changes: [{ questionId: question.id, value: [no.id] }] }));
  const added = await admin("audits", "POST", `/audits/${audit.id}/attachments`, {
    questionId: question.id,
    kind: "photo",
    fileName: FILE,
    contentType: "image/png",
    size: PIXEL.length,
  });
  ok(added, 201);
  const { attachment, upload } = added.body as Json;
  const sent = await request.post(upload.url, {
    multipart: { ...(upload.fields as Record<string, string>), file: { name: FILE, mimeType: "image/png", buffer: PIXEL } },
  });
  expect(sent.status(), await sent.text()).toBeLessThan(300);
  ok(await admin("audits", "POST", `/attachments/${attachment.id}/complete`));
  ok(await admin("audits", "POST", `/audits/${audit.id}/submit`));

  // The relay carries media.added to the media consumer; the gallery lists the photo.
  await expect(async () => {
    const res = await admin("media", "GET", `/items?q=${encodeURIComponent(FILE)}`);
    ok(res);
    expect((res.body as Json).total).toBe(1);
  }).toPass({ timeout: 60_000 });

  await page.goto("/media");
  await expect(page.getByRole("heading", { name: "Media gallery" })).toBeVisible(SLOW);
  await page.getByRole("searchbox", { name: "Search media" }).fill(FILE);
  await page.getByRole("searchbox", { name: "Search media" }).press("Enter");
  await page.getByRole("button", { name: "More filters" }).click();
  await page.getByLabel("Failed questions only").check();
  await page.getByRole("button", { name: "Done", exact: true }).click();
  const card = page.getByRole("listitem").filter({ hasText: FILE });
  await expect(card).toHaveCount(1, SLOW);
  await expect(card).toContainText("Photo from Audit");
  await expect(card.getByRole("img")).toHaveAttribute("alt", `Photo for ${QUESTION}`);

  // The same file as a row, then back to cards; the choice is remembered (023).
  await page.getByRole("button", { name: "List", exact: true }).click();
  await expect(page.getByRole("table", { name: "Media" }).getByRole("link", { name: FILE })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("table", { name: "Media" })).toBeVisible(SLOW);
  await page.getByRole("button", { name: "Grid", exact: true }).click();
  await page.getByRole("searchbox", { name: "Search media" }).fill(FILE);
  await page.getByRole("searchbox", { name: "Search media" }).press("Enter");
  await expect(card).toHaveCount(1, SLOW);

  // The item page shows the photo large with its question, answer and the audit it came from.
  await card.getByRole("link", { name: `Open ${FILE}` }).click();
  await expect(page.getByRole("heading", { name: FILE })).toBeVisible(SLOW);
  const facts = page.locator("dl");
  await expect(facts).toContainText(QUESTION);
  await expect(facts).toContainText("No");
  await expect(facts).toContainText(`(${site.timeZone})`);
  const photo = await request.get((await page.getByRole("link", { name: "Download" }).getAttribute("href"))!);
  expect(photo.status()).toBe(200);
  expect(Buffer.compare(await photo.body(), PIXEL)).toBe(0);

  // A media report of the selection; the consumer makes the PDF and it downloads.
  await page.getByRole("link", { name: "Back to the media gallery" }).click();
  await page.getByRole("searchbox", { name: "Search media" }).fill(FILE);
  await page.getByRole("searchbox", { name: "Search media" }).press("Enter");
  await expect(page.getByRole("listitem").filter({ hasText: FILE })).toHaveCount(1, SLOW);
  await page.getByLabel(`Select ${FILE}`).check();
  await page.getByRole("button", { name: "Make media report" }).click();
  const dialog = page.getByRole("dialog", { name: "Make media report" });
  await expect(dialog).toContainText(`Search: ${FILE}`);
  await dialog.getByRole("textbox", { name: /Title/ }).fill(REPORT);
  await dialog.getByRole("button", { name: "Make report" }).click();
  await expect(page.getByRole("heading", { name: "Media reports" })).toBeVisible(SLOW);
  const row = page.getByRole("row").filter({ hasText: REPORT });
  await expect(row).toContainText("Ready", { timeout: 60_000 });
  const reports = await admin("media", "GET", "/reports");
  ok(reports);
  const made = (reports.body as Json).items.find((r: Json) => r.title === REPORT);
  expect(made.pages).toBe(2);
  const link = await admin("media", "GET", `/reports/${made.id}/link`);
  ok(link);
  const pdf = await request.get((link.body as Json).url);
  expect(pdf.status()).toBe(200);
  expect((await pdf.body()).subarray(0, 5).toString()).toBe("%PDF-");
});
