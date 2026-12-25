import { expect, test } from "@playwright/test";
import { signIn, USERS } from "./helpers";

// Feature 011 end to end (plan A13): a key made on the API keys page works through the gateway
// and the key authorizer, is limited to its permissions, and stops at once when revoked. The
// reference is open without a key and readable in the product.
test("an API key made in the product calls the public API until it is revoked", async ({ page, request }) => {
  const name = `E2E sync ${Date.now().toString(36)}`;
  await signIn(page, USERS.admin);
  await page.goto("/configuration/api-keys");
  await page.getByRole("button", { name: "Add API key" }).click();
  const form = page.getByRole("dialog", { name: "Add API key" });
  await form.getByLabel("Name").fill(name);
  await form.getByRole("checkbox", { name: "Write locations" }).check();
  await form.getByRole("button", { name: "Create key" }).click();

  const shown = page.getByRole("dialog", { name: `Key ${name} created` });
  const secret = await shown.getByLabel("API key").inputValue();
  expect(secret).toMatch(/^ga_/);
  await shown.getByRole("button", { name: "I have saved the key" }).click();
  await expect(shown).toBeHidden();
  await expect(page.getByRole("table", { name: "API keys" }).getByText(name)).toBeVisible();

  const auth = { Authorization: `Bearer ${secret}` };
  const listed = await request.get("/v1/locations?limit=5", { headers: auth });
  expect(listed.status()).toBe(200);
  const body = await listed.json();
  expect(Array.isArray(body.items)).toBe(true);

  // The key holds no actions permission: the service refuses with 403.
  const refused = await request.get("/v1/actions", { headers: auth });
  expect(refused.status()).toBe(403);
  expect((await refused.json()).error.code).toBeTruthy();

  const noKey = await request.get("/v1/locations");
  expect(noKey.status()).toBe(401);
  expect((await noKey.json()).error.code).toBe("missing_key");

  await page.getByRole("button", { name: `Actions for ${name}` }).click();
  await page.getByRole("button", { name: `Revoke ${name}` }).click();
  await page.getByRole("dialog", { name: "Revoke key?" }).getByRole("button", { name: "Revoke" }).click();
  await expect(page.getByText(`${name} revoked`)).toBeVisible();
  const revoked = await request.get("/v1/locations", { headers: auth });
  expect(revoked.status()).toBe(401);
  expect((await revoked.json()).error.code).toBe("key_revoked");
});

test("the reference is open without a key and readable in the product", async ({ page, request }) => {
  const document = await request.get("/v1/openapi.json");
  expect(document.status()).toBe(200);
  const reference = await document.json();
  expect(reference.openapi).toBe("3.1.0");
  expect(Object.keys(reference.paths)).toContain("/v1/locations");

  await signIn(page, USERS.admin);
  await page.goto("/configuration/api-keys");
  await page.getByRole("main").getByRole("link", { name: "API reference" }).first().click();
  await expect(page.getByRole("heading", { name: "API reference" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "GET /v1/locations", exact: true })).toBeVisible();
});
