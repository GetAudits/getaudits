import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { existsSync } from "node:fs";
import { join } from "node:path";
import { createChecklist, publishedChecklist, signIn } from "./helpers";

// 014 T4: every built screen in light and dark, plus phone views of the menu sheet and the audit
// run (plan A8), with three checks on each:
// - AC-014-10: axe reports no serious or critical issue, and the screen matches its approved
//   snapshot;
// - AC-014-08: with reduced motion set, no element has an animation or transition that runs.
//
// Tenant b's admin signs in: no other spec writes to tenant b, so these screens show the seed
// and nothing a previous spec left behind. Snapshots compare on Linux, where CI renders them and
// where the approved ones were made; a screen with no approved snapshot, or any run elsewhere,
// writes its shot to test-results/unapproved for a person to look at (plan A8).

const ADMIN_B = "e2e-b-admin";
const COMPARE = process.platform === "linux";
const SLOW = { timeout: 30_000 };

type Screen = { name: string; path: string };

/** The built screens with a fixed address, by module (specs/screen-coverage.md). */
const MODULES: Record<string, Screen[]> = {
  shell: [
    { name: "home", path: "/" },
    { name: "all-screens", path: "/home" },
    { name: "account", path: "/account" },
  ],
  configuration: [
    "companies",
    "locations",
    "users",
    "roles",
    "permissions",
    "departments",
    "people-seen",
    "group-audits",
    "custom-fields",
    "associations",
    "hierarchy",
    "tags",
    "api-keys",
    "governance",
    "sessions",
    "past-changes",
    "audit-trail",
    "billing",
    "api-reference",
  ].map((s) => ({ name: `configuration-${s}`, path: `/configuration/${s}` })),
  forms: [
    { name: "forms-library", path: "/forms" },
    { name: "forms-checklists", path: "/forms/checklists" },
    { name: "forms-templates", path: "/forms/templates" },
    { name: "forms-get-started", path: "/forms/get-started" },
    { name: "forms-get-started-requests", path: "/forms/get-started/requests" },
  ],
  schedules: [
    { name: "schedules-list", path: "/schedules" },
    { name: "schedules-archived", path: "/schedules/archived" },
    { name: "schedules-import", path: "/schedules/import" },
    { name: "schedules-new", path: "/schedules/new" },
  ],
  audits: [
    { name: "audits-list", path: "/audits" },
    { name: "audits-start", path: "/audits/start" },
    { name: "audits-start-group", path: "/audits/start-group" },
  ],
  actions: [
    { name: "actions-list", path: "/actions" },
    { name: "actions-mine", path: "/actions/mine" },
    { name: "actions-assignees", path: "/actions/assignees" },
    { name: "actions-schedules", path: "/actions/schedules" },
    { name: "actions-extensions", path: "/actions/extensions" },
    { name: "actions-settings", path: "/actions/settings" },
  ],
  reports: [
    { name: "reports-list", path: "/reports" },
    { name: "reports-settings", path: "/reports/settings" },
  ],
  notifications: ["", "preferences", "system", "custom", "templates", "rules", "channels", "deliveries", "broadcasts", "webhooks"].map(
    (s) => ({ name: `notifications-${s || "inbox"}`, path: `/notifications${s ? `/${s}` : ""}` }),
  ),
  analytics: [
    "brief",
    "dashboard",
    "summary",
    "trends",
    "performance",
    "performance/auditors",
    "actions",
    "incidents",
    "incidents/summary",
    "search",
    "search/answers",
    "export",
    "insights",
    "settings",
    "management",
    "configuration-health",
  ].map((s) => ({ name: `analytics-${s.replace("/", "-")}`, path: `/analytics/${s}` })),
  workflows: [
    { name: "workflows-list", path: "/workflows" },
    { name: "workflows-archived", path: "/workflows/archived" },
    { name: "workflows-new", path: "/workflows/new" },
    { name: "workflows-approvals", path: "/workflows/approvals" },
  ],
  media: [
    { name: "media-gallery", path: "/media" },
    { name: "media-reports", path: "/media/reports" },
  ],
  copilot: [
    { name: "copilot", path: "/copilot" },
    { name: "copilot-settings", path: "/copilot/settings" },
  ],
};

/** Waits until the screen has stopped loading: no request in flight, no skeleton, fonts in. */
async function settled(page: Page): Promise<void> {
  await page.waitForLoadState("networkidle");
  await expect(page.locator(".ga-skeleton")).toHaveCount(0, SLOW);
  await expect(page.locator("main")).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
}

/** AC-014-10: no serious or critical axe issue (WCAG 2.1 A and AA rules). */
async function noSeriousIssues(page: Page, label: string): Promise<void> {
  const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  const serious = result.violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map((v) => `${v.id} (${v.impact}): ${v.help}\n    ${v.nodes.map((n) => n.target.join(" ")).slice(0, 5).join("\n    ")}`);
  expect.soft(serious, `axe on ${label}`).toEqual([]);
}

/** AC-014-08: with reduced motion set, nothing on the page animates or transitions. The button
 * spinner is the one exception: it shows work in progress and slows down instead (FR-014-12). */
async function nothingMoves(page: Page, label: string): Promise<void> {
  const moving = await page.evaluate(() => {
    const longest = (list: string) => Math.max(...list.split(",").map((d) => (d.trim().endsWith("ms") ? parseFloat(d) : parseFloat(d) * 1000)));
    const out: string[] = [];
    for (const el of Array.from(document.querySelectorAll<HTMLElement>("body *"))) {
      if (el.closest(".ga-button__spinner")) continue;
      const style = getComputedStyle(el);
      const animated = style.animationName !== "none" && longest(style.animationDuration) > 0.01;
      const transitions = style.transitionProperty !== "none" && longest(style.transitionDuration) > 0.01;
      if (animated || transitions) out.push(`${el.tagName.toLowerCase()}.${String(el.className).split(" ").join(".")}`);
    }
    return out.slice(0, 10);
  });
  expect.soft(moving, `moving elements on ${label}`).toEqual([]);
}

/** Nothing sticks out past either edge of the screen, so the page never scrolls sideways and
 * nothing is cut off (a phone found the header doing both, 014 T4). Lists what sticks out. */
async function fitsTheScreen(page: Page, label: string): Promise<void> {
  const out = await page.evaluate(() => {
    const width = document.documentElement.clientWidth;
    const clippedInside = (el: Element) => {
      for (let a = el.parentElement; a; a = a.parentElement) {
        // The menu and the page scroll areas (#575) scroll only up and down; what sticks out of them
        // sideways still counts.
        if (a.classList.contains("ga-shell__scroll") || a.classList.contains("ga-menu__pages")) continue;
        const x = getComputedStyle(a).overflowX;
        const box = a.getBoundingClientRect();
        if (x !== "visible" && box.right <= width + 1 && box.left >= -1) return true;
      }
      return false;
    };
    return Array.from(document.querySelectorAll("body *"))
      .filter((el) => {
        // Only what is drawn: a closed <details> keeps its content laid out but not shown.
        if (!el.checkVisibility({ visibilityProperty: true })) return false;
        const box = el.getBoundingClientRect();
        return box.width > 0 && (box.right > width + 1 || box.left < -1) && !clippedInside(el);
      })
      .map((el) => `${el.tagName.toLowerCase()}.${String(el.className).split(" ").join(".")}`)
      .slice(0, 5);
  });
  expect.soft(out, `sideways scroll on ${label}`).toEqual([]);
}

/** No words run into other words, or out of the button, link or tab that holds them (029: the
 * phone's menu labels did both). Looks at what is drawn, so clipped and hidden text is left out. */
async function wordsKeepApart(page: Page, label: string): Promise<void> {
  const out = await page.evaluate(() => {
    type Clip = { left: number; top: number; right: number; bottom: number };
    type Drawn = Clip & { el: Element; layer: Element | null; text: string };
    const width = document.documentElement.clientWidth;
    // What is fixed or sticky lies over the page on purpose; words are compared within one layer.
    const layerOf = (el: Element) => {
      for (let a: Element | null = el; a; a = a.parentElement) {
        if (["fixed", "sticky"].includes(getComputedStyle(a).position)) return a;
      }
      return null;
    };
    const drawn: Drawn[] = [];
    const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (walk.nextNode()) {
      const node = walk.currentNode as Text;
      const el = node.parentElement;
      if (!node.data.trim() || !el || el.closest("script, style, svg, option, .ga-visually-hidden, [aria-hidden=true]")) continue;
      if (!el.checkVisibility({ visibilityProperty: true, opacityProperty: true })) continue;
      const clip: Clip = { left: 0, top: -Infinity, right: width, bottom: Infinity };
      for (let a: Element | null = el; a; a = a.parentElement) {
        const s = getComputedStyle(a);
        if (s.overflowX === "visible" && s.overflowY === "visible" && s.clipPath === "none") continue;
        const b = a.getBoundingClientRect();
        clip.left = Math.max(clip.left, b.left);
        clip.top = Math.max(clip.top, b.top);
        clip.right = Math.min(clip.right, b.right);
        clip.bottom = Math.min(clip.bottom, b.bottom);
      }
      const range = document.createRange();
      range.selectNodeContents(node);
      for (const r of Array.from(range.getClientRects())) {
        const box = {
          left: Math.max(r.left, clip.left),
          top: Math.max(r.top, clip.top),
          right: Math.min(r.right, clip.right),
          bottom: Math.min(r.bottom, clip.bottom),
        };
        if (box.right - box.left > 2 && box.bottom - box.top > 2) drawn.push({ ...box, el, layer: layerOf(el), text: node.data.trim().slice(0, 40) });
      }
    }
    const found = new Set<string>();
    drawn.forEach((a, i) => {
      for (const b of drawn.slice(i + 1)) {
        if (a.layer !== b.layer) continue;
        const x = Math.min(a.right, b.right) - Math.max(a.left, b.left);
        const y = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
        if (x > 1 && y > 4) found.add(`"${a.text}" over "${b.text}"`);
      }
    });
    for (const holder of Array.from(document.querySelectorAll("a, button, th, .ga-badge, .ga-status"))) {
      const box = holder.getBoundingClientRect();
      if (box.width < 3 || holder.closest(".ga-visually-hidden, .ga-stepper")) continue;
      const out = drawn.find((t) => holder.contains(t.el) && (t.left < box.left - 1 || t.right > box.right + 1));
      if (out) found.add(`"${out.text}" sticks out of its ${holder.tagName.toLowerCase()}`);
    }
    return Array.from(found).slice(0, 5);
  });
  expect.soft(out, `overlapping words on ${label}`).toEqual([]);
}

/** Dates, times and generated ids change from run to run; they are masked in the snapshots. */
function volatile(page: Page) {
  return [page.locator("time"), page.locator("[data-volatile]")];
}

/** Compares the screen with its approved snapshot. A screen with none yet (or a run off Linux)
 * leaves its shot in test-results/unapproved for a person to review and approve, and says so in
 * the report, rather than failing: approval is a person's step (plan A8). */
async function shoot(page: Page, name: string): Promise<void> {
  const file = `${name}.png`;
  if (COMPARE && existsSync(test.info().snapshotPath(file, { kind: "screenshot" }))) {
    await expect(page).toHaveScreenshot(file, { mask: volatile(page), animations: "disabled", caret: "hide" });
    return;
  }
  await page.screenshot({ path: join(test.info().project.outputDir, "unapproved", file), mask: volatile(page) });
  test.info().annotations.push({ type: "unapproved snapshot", description: name });
}

/** One screen in both themes: settle, check, shoot, switch the device theme, check, shoot. */
async function both(page: Page, screen: Screen): Promise<void> {
  for (const theme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme: theme, reducedMotion: "reduce" });
    await expect(page.locator(".ga-theme").first()).toHaveAttribute("data-theme", theme);
    await settled(page);
    const label = `${screen.name} (${theme})`;
    await noSeriousIssues(page, label);
    await nothingMoves(page, label);
    await fitsTheScreen(page, label);
    await wordsKeepApart(page, label);
    await shoot(page, `${screen.name}-${theme}`);
  }
}

test.use({ viewport: { width: 1280, height: 800 }, colorScheme: "light", reducedMotion: "reduce" });

test("sign-in page, light and dark", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByLabel("Test user subject")).toBeVisible();
  for (const theme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme: theme, reducedMotion: "reduce" });
    await page.evaluate(() => document.fonts.ready);
    await noSeriousIssues(page, `sign-in (${theme})`);
    await nothingMoves(page, `sign-in (${theme})`);
    await shoot(page, `sign-in-${theme}`);
  }
});

// 020 T2 (AC-020-01, 02): the brand panel beside the form from 1024 pixels up, a band above it on
// phones and tablets; nothing sticks out at any width, in either theme.
for (const width of [390, 820, 1280, 1920]) {
  test(`sign-in frame at ${width} pixels`, async ({ page }) => {
    await page.setViewportSize({ width, height: width < 960 ? 844 : 900 });
    await page.goto("/login");
    await expect(page.getByRole("region", { name: "Sign in to GetAudits" })).toBeVisible();
    const panel = page.getByRole("complementary", { name: "About GetAudits" });
    await expect(panel.getByText("Every answer, on the record.")).toBeVisible();
    await expect(panel.locator(".ga-scene__art")).toBeVisible();
    for (const theme of ["light", "dark"] as const) {
      await page.emulateMedia({ colorScheme: theme, reducedMotion: "reduce" });
      await page.evaluate(() => document.fonts.ready);
      const label = `sign-in at ${width} (${theme})`;
      await noSeriousIssues(page, label);
      await nothingMoves(page, label);
      await fitsTheScreen(page, label);
      await shoot(page, `sign-in-${width}-${theme}`);
    }
  });
}

// 021 T3 (AC-021-05): the sign-up page on a phone and a laptop, in both themes.
for (const width of [390, 1280]) {
  test(`sign-up page at ${width} pixels`, async ({ page }) => {
    await page.setViewportSize({ width, height: width < 960 ? 844 : 900 });
    await page.goto("/sign-up");
    await expect(page.getByRole("region", { name: "Start your free trial" })).toBeVisible();
    for (const theme of ["light", "dark"] as const) {
      await page.emulateMedia({ colorScheme: theme, reducedMotion: "reduce" });
      await page.evaluate(() => document.fonts.ready);
      const label = `sign-up at ${width} (${theme})`;
      await noSeriousIssues(page, label);
      await fitsTheScreen(page, label);
      await shoot(page, `sign-up-${width}-${theme}`);
    }
  });
}

for (const [module, screens] of Object.entries(MODULES)) {
  test(`${module}: every screen, light and dark`, async ({ page }) => {
    test.setTimeout(30_000 + screens.length * 20_000);
    await signIn(page, ADMIN_B);
    for (const screen of screens) {
      await test.step(screen.name, async () => {
        await page.goto(screen.path);
        await both(page, screen);
      });
    }
  });
}

test("overlays: command palette and a filter popover stay still and pass axe", async ({ page }) => {
  await signIn(page, ADMIN_B);
  await page.goto("/audits");
  await settled(page);
  await page.getByRole("search", { name: "Filters" }).getByRole("button", { name: /^Status(:|$)/ }).click();
  await nothingMoves(page, "filter popover");
  await noSeriousIssues(page, "filter popover");
  await shoot(page, "overlay-filter-popover-light");
  await page.keyboard.press("Escape");
  await page.keyboard.press("Control+k");
  await expect(page.getByRole("dialog", { name: "Go to" })).toBeVisible();
  await nothingMoves(page, "command palette");
  await noSeriousIssues(page, "command palette");
  await shoot(page, "overlay-palette-light");
});

test.describe("phone", () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });

  test("no screen scrolls sideways or runs words together on a phone", async ({ page }) => {
    const all = Object.values(MODULES).flat();
    test.setTimeout(30_000 + all.length * 5_000);
    await signIn(page, ADMIN_B);
    for (const screen of all) {
      await test.step(screen.name, async () => {
        await page.goto(screen.path);
        await settled(page);
        await fitsTheScreen(page, `${screen.name} (phone)`);
        await wordsKeepApart(page, `${screen.name} (phone)`);
      });
    }
  });

  test("the menu's labels keep apart on the smallest phone, with every area (029)", async ({ page }) => {
    await page.setViewportSize({ width: 320, height: 640 });
    // Staff see one area more than anyone else.
    await signIn(page, "e2e-b-owner");
    await expect(page.getByRole("list", { name: "Areas" }).getByRole("listitem")).toHaveCount(7);
    await settled(page);
    await wordsKeepApart(page, "menu at 320");
  });

  test("menu sheet and audit run on a phone, light and dark", async ({ page }) => {
    test.setTimeout(120_000);
    await signIn(page, ADMIN_B);
    // A published checklist of tenant b to run; the audits service learns of it through the relay.
    await publishedChecklist(page, "Visual check");

    await page.goto("/");
    await settled(page);
    const sheet = page.getByRole("button", { name: /^Menu/ });
    await sheet.click();
    await expect(sheet).toHaveAttribute("aria-expanded", "true");
    await both(page, { name: "phone-menu-sheet", path: "/" });

    await page.goto("/audits/start");
    const location = page.getByRole("combobox", { name: "Location" });
    const site = await location.locator("option", { hasText: "Site One B" }).getAttribute("value");
    await location.selectOption(site ?? "");
    await expect(page.getByRole("radio", { name: /Visual check/ })).toBeVisible(SLOW);
    await page.getByRole("radio", { name: /Visual check/ }).check();
    await page.getByRole("button", { name: "Start", exact: true }).click();
    await expect(page.getByText("Is the area safe?")).toBeVisible(SLOW);
    await both(page, { name: "phone-audit-run", path: page.url() });
  });

  // After the audit run, so the Brief shows its unfinished audit as a row.
  test("the Brief on a phone, light and dark (015)", async ({ page }) => {
    await signIn(page, ADMIN_B);
    await page.goto("/analytics/brief");
    await both(page, { name: "phone-brief", path: "/analytics/brief" });
  });

  test("analytics Home on a phone, light and dark (016)", async ({ page }) => {
    await signIn(page, ADMIN_B);
    await page.goto("/analytics");
    await settled(page);
    await both(page, { name: "phone-analytics-home", path: "/analytics" });
  });
});

test.describe("tablet", () => {
  test.use({ viewport: { width: 820, height: 1180 }, hasTouch: true, isMobile: true });

  test("the Brief on a tablet, light and dark (015)", async ({ page }) => {
    await signIn(page, ADMIN_B);
    await page.goto("/analytics/brief");
    await both(page, { name: "tablet-brief", path: "/analytics/brief" });
  });

  test("analytics Home on a tablet, light and dark (016)", async ({ page }) => {
    await signIn(page, ADMIN_B);
    await page.goto("/analytics");
    await settled(page);
    await both(page, { name: "tablet-analytics-home", path: "/analytics" });
  });
});

// 016 T6 (FR-016-14, AC-016-06): the composed header, Home and the Brief on wide screens.
for (const width of [1440, 1920]) {
  test.describe(`desktop ${width}`, () => {
    test.use({ viewport: { width, height: 900 } });

    test(`header, Home and the Brief at ${width} pixels, light and dark (016)`, async ({ page }) => {
      await signIn(page, ADMIN_B);
      for (const screen of [
        { name: `w${width}-analytics-home`, path: "/analytics" },
        { name: `w${width}-brief`, path: "/analytics/brief" },
      ]) {
        await test.step(screen.name, async () => {
          await page.goto(screen.path);
          await settled(page);
          await both(page, screen);
        });
      }
    });
  });
}

// 018 T6 (FR-018-01, FR-018-16, AC-018-10): the screens 018 reshaped, at every device width the
// standards name, in both themes, with no sideways scroll and no serious axe issue.
const WIDTHS = [
  { width: 360, height: 780, touch: true },
  { width: 390, height: 844, touch: true },
  { width: 820, height: 1180, touch: true },
  { width: 1280, height: 800, touch: false },
  { width: 1920, height: 1080, touch: false },
];

for (const { width, height, touch } of WIDTHS) {
  test.describe(`018 screens at ${width}`, () => {
    test.use({ viewport: { width, height }, hasTouch: touch, isMobile: touch });

    test(`analytics, get started, templates and the builder at ${width} pixels, light and dark (018)`, async ({ page }) => {
      test.setTimeout(180_000);
      await signIn(page, ADMIN_B);
      for (const screen of [
        { name: `w${width}-analytics-dashboard`, path: "/analytics/dashboard" },
        { name: `w${width}-analytics-trends`, path: "/analytics/trends" },
        { name: `w${width}-forms-get-started`, path: "/forms/get-started" },
        { name: `w${width}-forms-templates`, path: "/forms/templates" },
      ]) {
        await test.step(screen.name, async () => {
          await page.goto(screen.path);
          await settled(page);
          await both(page, screen);
        });
      }
      await test.step(`w${width}-forms-builder`, async () => {
        await createChecklist(page, `Widths ${width} ${Date.now().toString(36)}`);
        await settled(page);
        await both(page, { name: `w${width}-forms-builder`, path: page.url() });
      });
    });
  });
}
