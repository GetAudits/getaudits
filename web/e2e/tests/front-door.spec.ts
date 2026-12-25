import { expect, test } from "@playwright/test";
import { createServer, type Server } from "node:http";
import type { AddressInfo } from "node:net";
import { AUDITS_PORT, GATEWAY } from "../stack/config.mjs";
import { signIn, USERS } from "./helpers";

// 026: the APIs answer the site's own pages and nobody else (AC-026-01 to 03).

test("a script, a service's own address and a copy of the site are refused", async ({ page, request, browser }) => {
  const api = "/api/audits/audits";
  const own = page.waitForRequest((r) => r.url().includes("/api/platform/me"));
  await signIn(page, USERS.admin);
  const authorization = (await own).headers().authorization ?? "";
  expect(authorization).toMatch(/^Bearer /);

  // The site's own page gets an answer with this token.
  const inside = await page.evaluate(
    async ([url, token]) => (await fetch(url, { headers: { authorization: token } })).status,
    [api, authorization] as const,
  );
  expect(inside).toBe(200);

  // The same token from a script, and at the service's own address.
  const script = await request.get(`${GATEWAY}${api}`, { headers: { authorization } });
  expect(script.status()).toBe(403);
  expect((await script.json()).error.code).toBe("not_from_site");
  const direct = await request.get(`http://127.0.0.1:${AUDITS_PORT}${api}`, {
    headers: { authorization, origin: GATEWAY },
  });
  expect(direct.status()).toBe(403);

  // A copy of the site at another address, passing calls on to the real one with the same token.
  const copy: Server = createServer((_, answer) => {
    answer.setHeader("content-type", "text/html").end("<title>A copy</title>");
  });
  await new Promise<void>((done) => copy.listen(0, "127.0.0.1", done));
  try {
    const other = await (await browser.newContext()).newPage();
    await other.goto(`http://127.0.0.1:${(copy.address() as AddressInfo).port}/`);
    const outcome = await other.evaluate(
      async ([url, token]) => {
        try {
          return (await fetch(url, { headers: { authorization: token } })).status;
        } catch {
          return "blocked";
        }
      },
      [`${GATEWAY}${api}`, authorization] as const,
    );
    expect(["blocked", 403]).toContain(outcome);
    await other.context().close();
  } finally {
    copy.close();
  }
});

test("the site runs only its own scripts", async ({ page }) => {
  const answer = await page.goto("/");
  expect(answer?.headers()["content-security-policy"]).toContain("script-src 'self'");
  const ran = await page.evaluate(() => {
    const script = document.createElement("script");
    script.textContent = "window.__injected = true";
    document.body.append(script);
    return "__injected" in window;
  });
  expect(ran).toBe(false);
});
