import { expect, type APIRequestContext, type Page } from "@playwright/test";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { GATEWAY, ISSUER_PORT, MAIL_FILE, STACK_DIR } from "../stack/config.mjs";

/** Seeded test users (services/platform/src/getaudits_platform/seed.py, prefix E2E). */
export const USERS = {
  admin: "e2e-a-admin",
  auditor: "e2e-a-auditor",
  /** Tenant d's Owner: only the billing spec uses tenant d (009 T19). */
  billingOwner: "e2e-d-owner",
  /** The Owner of the company that plays GetAudits here, so the first product owner (027). */
  staff: "e2e-b-owner",
} as const;

/** Signs in through the host's fake sign-in page and waits for the shell. */
export async function signIn(page: Page, subject: string): Promise<void> {
  await page.goto("/");
  await page.getByLabel("Test user subject").fill(subject);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("combobox", { name: "Company" })).toBeVisible();
}

/** Opens a page from the menu (023): the area opens its first page and lists the others beside it. */
export async function openFromMenu(page: Page, area: string, pageLabel: string): Promise<void> {
  const menu = page.getByRole("navigation", { name: "Main" });
  await menu.getByRole("link", { name: area, exact: true }).click();
  await menu.getByRole("link", { name: pageLabel, exact: true }).click();
}

/** Picks a company in the host's switcher by the start of its name. */
export async function selectCompany(page: Page, name: string): Promise<void> {
  const switcher = page.getByRole("combobox", { name: "Company" });
  const value = await switcher.locator("option", { hasText: name }).getAttribute("value");
  if (!value) throw new Error(`No company option containing "${name}"`);
  await switcher.selectOption(value);
}

/** Seed written by `local-stack.py prepare` (tenant "a" is the one the specs use). */
export type Seed = {
  a: {
    tenant_id: string;
    /** The tenant code, as in the tenant's sign-in address `/login/<code>` (009 T30). */
    code: string;
    companies: string[];
    locations: string[];
    roles: Record<string, string>;
    users: Record<string, { id: string; sub: string }>;
  };
};
export function seed(): Seed {
  return JSON.parse(readFileSync(join(STACK_DIR, "seed.json"), "utf-8")) as Seed;
}

/** The subject the fake identity gave an invited email (web/e2e/.stack/invites.jsonl). */
export function invitedSubject(email: string): string {
  const lines = readFileSync(join(STACK_DIR, "invites.jsonl"), "utf-8").split("\n").filter(Boolean);
  const found = lines.map((l) => JSON.parse(l) as { event: string; email: string; sub: string }).find(
    (e) => e.event === "invite" && e.email === email,
  );
  if (!found) throw new Error(`No invitation recorded for ${email}`);
  return found.sub;
}

/** A unique, clearly fake email for one test run. */
export const testEmail = (label: string) => `${label}-${Date.now().toString(36)}@example.test`;

/** Calls the platform API through the gateway as a test user (setup steps only). */
export async function apiAs(request: APIRequestContext, subject: string) {
  const issued = await request.post(`http://127.0.0.1:${ISSUER_PORT}/token`, { data: { sub: subject } });
  expect(issued.ok()).toBe(true);
  const token = ((await issued.json()) as { access_token: string }).access_token;
  return async (method: string, path: string, body?: unknown, companyId?: string) => {
    const res = await request.fetch(`/api/platform${path}`, {
      method,
      data: body,
      headers: { Origin: GATEWAY, Authorization: `Bearer ${token}`, ...(companyId ? { "X-Company-Id": companyId } : {}) },
    });
    return { status: res.status(), body: (await res.json()) as Record<string, unknown> & { id: string } };
  };
}

/** Invites a person with a role through the API and returns their test subject. */
export async function invite(
  call: Awaited<ReturnType<typeof apiAs>>,
  roleId: string,
  licenceType: "FULL" | "LITE" | "GUEST",
  label: string,
): Promise<string> {
  const email = testEmail(label);
  const res = await call("POST", "/users/invite", { firstName: "Test", lastName: label, email, licenceType, roleId });
  expect(res.status, JSON.stringify(res.body)).toBe(201);
  return invitedSubject(email);
}

/** Creates a checklist from scratch in the forms remote and opens it in the builder. */
export async function createChecklist(page: Page, name: string): Promise<void> {
  await page.goto("/forms");
  await page.getByRole("button", { name: "Start from scratch" }).click();
  const dialog = page.getByRole("dialog", { name: "New checklist" });
  await dialog.getByRole("textbox", { name: /^Name/ }).fill(name);
  await dialog.getByRole("button", { name: "Create and open" }).click();
  // The builder is a lazily loaded screen; on a busy CI runner its first load after a create has
  // taken over 10 seconds (PR #222), so this one wait gets longer than the default.
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible({ timeout: 25_000 });
}

/** Adds a Yes / No / N/A question to the first section of the open checklist. */
export async function addYesNoQuestion(page: Page, text: string): Promise<void> {
  await page.getByRole("button", { name: "Add question to Section 1" }).click();
  await page.getByRole("dialog", { name: "Add a question to Section 1" }).getByRole("button", { name: /^Single choice/ }).click();
  const dialog = page.getByRole("dialog", { name: "Add Single choice question" });
  await dialog.getByRole("textbox", { name: /^Question/ }).fill(text);
  await dialog.getByRole("combobox", { name: "Answer preset" }).selectOption({ label: "Yes / No / N/A" });
  await dialog.getByRole("button", { name: "Use preset" }).click();
  await dialog.getByRole("button", { name: "Save question" }).click();
  await expect(dialog).toBeHidden();
}

/** Creates a checklist with one question and publishes it; returns once version 1 is out. */
export async function publishedChecklist(page: Page, name: string): Promise<void> {
  await createChecklist(page, name);
  await addYesNoQuestion(page, "Is the area safe?");
  await expect(page.getByRole("status", { name: "Save status" })).toHaveText("Saved");
  await page.getByRole("button", { name: "Publish" }).click();
  await expect(page.getByText("Version 1 published.")).toBeVisible();
}

/** A call to any service through the gateway as a test user, with the platform's access grant
 * for module services, as the host sends it (ADR-005). Setup and checks only. */
export type ServiceCall = (
  service: string,
  method: string,
  path: string,
  body?: unknown,
) => Promise<{
  status: number;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any -- parsed JSON, checked by each spec's assertions
  body: any;
  bytes: Buffer;
  type: string;
}>;

export async function servicesAs(request: APIRequestContext, subject: string): Promise<ServiceCall> {
  const issued = await request.post(`http://127.0.0.1:${ISSUER_PORT}/token`, { data: { sub: subject } });
  expect(issued.ok()).toBe(true);
  const token = ((await issued.json()) as { access_token: string }).access_token;
  const grants = new Map<string, string>();
  const grantFor = async (service: string) => {
    if (service === "platform") return undefined;
    if (!grants.has(service)) {
      const res = await request.get(`/api/platform/me/access-grant?service=${service}`, {
        headers: { Origin: GATEWAY, Authorization: `Bearer ${token}` },
      });
      expect(res.ok(), `grant for ${service}: ${res.status()}`).toBe(true);
      grants.set(service, ((await res.json()) as { grant: string }).grant);
    }
    return grants.get(service);
  };
  return async (service, method, path, body) => {
    const grant = await grantFor(service);
    const res = await request.fetch(`/api/${service}${path}`, {
      method,
      data: body,
      headers: { Origin: GATEWAY, Authorization: `Bearer ${token}`, ...(grant ? { "X-Access-Grant": grant } : {}) },
    });
    const bytes = await res.body();
    const type = res.headers()["content-type"] ?? "";
    const parsed = type.includes("json") && bytes.length ? JSON.parse(bytes.toString("utf-8")) : null;
    return { status: res.status(), body: parsed, bytes, type };
  };
}

/** Emails the local stack wrote (web/e2e/.stack/mail.jsonl), one per line. */
export type Mail = { at: string; to: string; subject: string; text: string; tags?: Record<string, string> };
export function mails(): Mail[] {
  if (!existsSync(MAIL_FILE)) return [];
  return readFileSync(MAIL_FILE, "utf-8")
    .split("\n")
    .filter(Boolean)
    .map((line) => JSON.parse(line) as Mail);
}
