import { defineConfig } from "@playwright/test";
import {
  ACTIONS_PORT,
  AUDITS_PORT,
  NOTIFICATIONS_PORT,
  ANALYTICS_PORT,
  INTERNAL_PORTS,
  REPORTS_PORT,
  SWEEPER_PORTS,
  CONSUMER_PORTS,
  FORMS_PORT,
  GATEWAY,
  ISSUER_PORT,
  PLATFORM_INTERNAL_PORT,
  AUDITS_INTERNAL_PORT,
  PLATFORM_PORT,
  PUBLIC_PORT,
  RAZORPAY_PORT,
  REPO,
  SCHEDULES_PORT,
  WORKFLOWS_PORT,
  MEDIA_PORT,
  COPILOT_PORT,
  JOINING_PORT,
} from "./stack/config.mjs";

// Headless Edge by default (installed on Windows, no browser download); CI sets
// PW_CHANNEL=chromium after `playwright install chromium` (T26).
const channel = process.env.PW_CHANNEL ?? "msedge";
// How long each server of the stack may take to answer. A slower machine starting every service
// at once can set PW_START_TIMEOUT (milliseconds); CI keeps the default.
const START_TIMEOUT = Number(process.env.PW_START_TIMEOUT ?? 60_000);

export default defineConfig({
  testDir: "tests",
  // One worker: the rollback spec rewrites the shared remotes.json.
  workers: 1,
  fullyParallel: false,
  forbidOnly: Boolean(process.env.CI),
  retries: 0,
  timeout: 30_000,
  // 014 T4: approved snapshots are rendered on Linux (CI), one folder per spec, no platform
  // suffix; a small tolerance absorbs anti-aliasing, not layout or colour changes.
  expect: { timeout: 10_000, toHaveScreenshot: { maxDiffPixelRatio: 0.002 } },
  snapshotPathTemplate: "{testDir}/__screenshots__/{testFileName}/{arg}{ext}",
  reporter: [["list"]],
  use: {
    baseURL: GATEWAY,
    headless: true,
    channel: channel === "chromium" ? undefined : channel,
    trace: "retain-on-failure",
  },
  // Started after `node stack/prepare.mjs` (the e2e script) has built everything.
  webServer: [
    {
      command: "uv run python tools/local-stack.py issuer",
      cwd: REPO,
      url: `http://127.0.0.1:${ISSUER_PORT}/.well-known/jwks.json`,
      reuseExistingServer: false,
      timeout: START_TIMEOUT,
    },
    {
      command: "uv run python tools/local-stack.py razorpay",
      cwd: REPO,
      url: `http://127.0.0.1:${RAZORPAY_PORT}/health`,
      reuseExistingServer: false,
      timeout: START_TIMEOUT,
    },
    {
      command: "uv run python tools/local-stack.py platform",
      cwd: REPO,
      url: `http://127.0.0.1:${PLATFORM_PORT}/api/platform/health`,
      reuseExistingServer: false,
      timeout: START_TIMEOUT,
    },
    {
      command: "uv run python tools/local-stack.py forms",
      cwd: REPO,
      url: `http://127.0.0.1:${FORMS_PORT}/api/forms/health`,
      reuseExistingServer: false,
      timeout: START_TIMEOUT,
    },
    {
      command: "uv run python tools/local-stack.py schedules",
      cwd: REPO,
      url: `http://127.0.0.1:${SCHEDULES_PORT}/api/schedules/health`,
      reuseExistingServer: false,
      timeout: START_TIMEOUT,
    },
    {
      command: "uv run python tools/local-stack.py audits",
      cwd: REPO,
      url: `http://127.0.0.1:${AUDITS_PORT}/api/audits/health`,
      reuseExistingServer: false,
      timeout: START_TIMEOUT,
    },
    // Feature 006 APIs (T29).
    ...[
      ["actions", ACTIONS_PORT],
      ["reports", REPORTS_PORT],
      ["notifications", NOTIFICATIONS_PORT],
      // Feature 007 (T24).
      ["analytics", ANALYTICS_PORT],
      // Feature 009 (T6).
      ["workflows", WORKFLOWS_PORT],
      // Feature 009 (T10).
      ["media", MEDIA_PORT],
      // Feature 010 (T13): Copilot, with the scripted model.
      ["copilot", COPILOT_PORT],
      // Feature 033: invitations.
      ["joining", JOINING_PORT],
    ].map(([service, port]) => ({
      command: `uv run python tools/local-stack.py ${service}`,
      cwd: REPO,
      url: `http://127.0.0.1:${port}/api/${service}/health`,
      reuseExistingServer: false,
      timeout: START_TIMEOUT,
    })),
    // Sweepers: a spec posts /events to run one pass, as EventBridge does every 15 minutes.
    ...Object.entries(SWEEPER_PORTS).map(([service, port]) => ({
      command: `uv run python tools/local-stack.py sweeper ${service}`,
      cwd: REPO,
      url: `http://127.0.0.1:${port}/health`,
      reuseExistingServer: false,
      timeout: START_TIMEOUT,
    })),
    // The public API apps behind one local server (011 T12).
    {
      command: "uv run python tools/local-stack.py public",
      cwd: REPO,
      url: `http://127.0.0.1:${PUBLIC_PORT}/health`,
      reuseExistingServer: false,
      timeout: START_TIMEOUT,
    },
    // The platform's internal app, which the actions consumer calls (006 plan A3).
    {
      command: "uv run python tools/local-stack.py internal platform",
      cwd: REPO,
      url: `http://127.0.0.1:${PLATFORM_INTERNAL_PORT}/health`,
      reuseExistingServer: false,
      timeout: START_TIMEOUT,
    },
    // The audits internal app, which the reports consumer calls (006 plan A4).
    {
      command: "uv run python tools/local-stack.py internal audits",
      cwd: REPO,
      url: `http://127.0.0.1:${AUDITS_INTERNAL_PORT}/health`,
      reuseExistingServer: false,
      timeout: START_TIMEOUT,
    },
    // The schedules and actions internal apps, which the analytics API reads (007 plan A4).
    ...Object.entries(INTERNAL_PORTS).map(([service, port]) => ({
      command: `uv run python tools/local-stack.py internal ${service}`,
      cwd: REPO,
      url: `http://127.0.0.1:${port}/health`,
      reuseExistingServer: false,
      timeout: START_TIMEOUT,
    })),
    // Events between services (005 plan A3): one consumer app per consuming service, and the
    // relay loop that reads every outbox once a second.
    ...Object.entries(CONSUMER_PORTS).map(([service, port]) => ({
      command: `uv run python tools/local-stack.py consumer ${service}`,
      cwd: REPO,
      url: `http://127.0.0.1:${port}/health`,
      reuseExistingServer: false,
      timeout: START_TIMEOUT,
    })),
    {
      command: "uv run python tools/local-stack.py relay",
      cwd: REPO,
      wait: { stdout: /relay started/ },
      reuseExistingServer: false,
      timeout: START_TIMEOUT,
    },
    {
      command: "node stack/gateway.mjs",
      url: `${GATEWAY}/health`,
      reuseExistingServer: false,
      timeout: 30_000,
    },
  ],
});
