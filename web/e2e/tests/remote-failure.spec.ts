import { expect, test, type Page } from "@playwright/test";
import { selectCompany, signIn, USERS } from "./helpers";

// AC-001-03: when a remote fails to load or throws while rendering, the remote area shows an
// error panel and the menu and company switcher keep working.

async function shellStillWorks(page: Page): Promise<void> {
  const menu = page.getByRole("navigation", { name: "Main" });
  await expect(menu.getByRole("link", { name: "Setup", exact: true })).toBeVisible();
  await selectCompany(page, "Company Two A");
  await expect(page.getByRole("combobox", { name: "Company" })).toHaveValue(/[0-9a-f]{32}/);
  await expect(page.getByText("Configuration is not available right now")).toBeVisible();
}

test("a remote whose manifest answers 500 shows an error panel", async ({ page }) => {
  await page.route("**/remotes/configuration/*/mf-manifest.json", (route) =>
    route.fulfill({ status: 500, body: "server error" }),
  );
  await signIn(page, USERS.admin);
  await page.goto("/configuration");
  await expect(page.getByText("Configuration is not available right now")).toBeVisible();
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
  await shellStillWorks(page);
});

test("a remote that throws while rendering shows an error panel", async ({ page }) => {
  // Replace the exposed App module with one whose component throws on render.
  await page.route("**/remotes/configuration/*/assets/App-*.js", (route) =>
    route.fulfill({
      status: 200,
      contentType: "text/javascript",
      body: 'export default function App() { throw new Error("e2e: render failure"); }',
    }),
  );
  await signIn(page, USERS.admin);
  await page.goto("/configuration");
  await expect(page.getByText("Configuration is not available right now")).toBeVisible();
  await shellStillWorks(page);
});
