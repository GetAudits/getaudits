/* global URL */
// Ports and paths of the end to end stack, shared by prepare.mjs, gateway.mjs, the Playwright
// config and the specs. Ports match tools/local-stack.py.
import { join } from "node:path";
import { fileURLToPath } from "node:url";

export const REPO = fileURLToPath(new URL("../../../", import.meta.url));
export const STACK_DIR = join(REPO, "web/e2e/.stack");
export const HOST_DIR = join(STACK_DIR, "host");
/** The local remote store, laid out like the web bucket: remotes.json and remotes/<name>/<version>/. */
export const CDN_DIR = join(STACK_DIR, "cdn");

export const GATEWAY_PORT = 4300;
export const ISSUER_PORT = 8701;
export const PLATFORM_PORT = 8702;
export const FORMS_PORT = 8703;
export const SCHEDULES_PORT = 8704;
export const AUDITS_PORT = 8705;
/** The actions, reports and notifications APIs (tools/local-stack.py; 006 T29). */
export const ACTIONS_PORT = 8706;
export const REPORTS_PORT = 8707;
export const NOTIFICATIONS_PORT = 8708;
/** The analytics API (tools/local-stack.py; 007 T24). */
export const ANALYTICS_PORT = 8709;
/** The workflows API (tools/local-stack.py; 009 T6). */
export const WORKFLOWS_PORT = 8710;
/** The media API (tools/local-stack.py; 009 T10). */
export const MEDIA_PORT = 8711;
/** The copilot API with the scripted model (tools/local-stack.py; 010 T13). */
export const COPILOT_PORT = 8712;
/** The joining API (tools/local-stack.py; 033). */
export const JOINING_PORT = 8713;
/** The scripted model's answers, read by the copilot API when it starts (prepare.mjs writes it). */
export const COPILOT_SCRIPT = join(STACK_DIR, "copilot-script.json");
/** Sweeper apps; a spec posts /events to run one pass (tools/local-stack.py SWEEPER_PORTS). */
export const SWEEPER_PORTS = { actions: 8731, notifications: 8732, workflows: 8733, "action-schedules": 8734, webhooks: 8735, copilot: 8736, joining: 8737 };
/** Event consumer apps (tools/local-stack.py CONSUMER_PORTS). */
export const CONSUMER_PORTS = {
  audits: 8714,
  schedules: 8715,
  actions: 8716,
  reports: 8717,
  notifications: 8718,
  analytics: 8719,
  workflows: 8725,
  media: 8726,
  platform: 8728,
};
/** The platform's internal app (tools/local-stack.py PLATFORM_INTERNAL_PORT; 006 plan A3). */
export const PLATFORM_INTERNAL_PORT = 8722;
/** The audits internal app, which the reports consumer calls (006 plan A4). */
export const AUDITS_INTERNAL_PORT = 8721;
/** The schedules and actions internal apps, which the analytics API reads (007 plan A4). */
export const INTERNAL_PORTS = { schedules: 8723, actions: 8724, forms: 8727, analytics: 8729 };
/** The public API: key authorizer at /events and every public app under /v1 (011 plan A13). */
export const PUBLIC_PORT = 8740;
/** The fake Razorpay: billing calls and its checkout page (tools/local-stack.py; 009 T19). */
export const RAZORPAY_PORT = 8741;
export const GATEWAY = `http://127.0.0.1:${GATEWAY_PORT}`;

/** Two builds of the configuration remote, for the rollback spec. */
export const VERSIONS = ["1.0.0", "2.0.0"];
/** One build of the forms remote (feature 003). */
export const FORMS_VERSION = "1.0.0";
/** One build of the schedules remote (feature 004). */
export const SCHEDULES_VERSION = "1.0.0";
/** One build of the audits remote (feature 005). */
export const AUDITS_VERSION = "1.0.0";
/** One build each of the actions, reports and notifications remotes (feature 006). */
export const MODULE_VERSION = "1.0.0";
/** Emails of the stack, one JSON line each (tools/local-stack.py MAIL_FILE). */
export const MAIL_FILE = join(STACK_DIR, "mail.jsonl");

/**
 * The base a remote is built with: root-relative, so one build serves any site (012 T1, R1).
 * Its files load from the page's own origin, the gateway here and the site on a stage.
 */
export const remoteBase = (name, version) => `/remotes/${name}/${version}/`;
export const remoteEntry = (name, version) => `${GATEWAY}${remoteBase(name, version)}mf-manifest.json`;
