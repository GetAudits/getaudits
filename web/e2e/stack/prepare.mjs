/* global process, console */
// Prepares the end to end stack (T24): builds the host with the fake sign-in, builds the
// configuration remote as two versions, the forms remote (003 T17), the schedules remote
// (004 T15), the audits remote (005 T18) and the actions, reports and notifications remotes
// (006 T29) into a local remote store laid out like the web bucket, writes remotes.json, builds
// the manifest tool and recreates the seeded database with every service schema.
import { spawnSync } from "node:child_process";
import { mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join, relative } from "node:path";
import {
  AUDITS_VERSION,
  MODULE_VERSION,
  CDN_DIR,
  FORMS_VERSION,
  GATEWAY,
  HOST_DIR,
  REPO,
  SCHEDULES_VERSION,
  STACK_DIR,
  VERSIONS,
  remoteBase,
  remoteEntry,
  COPILOT_SCRIPT,
} from "./config.mjs";
import { copilotScript } from "./copilotScript.mjs";

function run(label, command, args, options = {}) {
  console.log(`\n> ${label}`);
  const result = spawnSync(command, args, { stdio: "inherit", shell: process.platform === "win32", ...options });
  if (result.status !== 0) {
    console.error(`${label} failed (exit ${result.status})`);
    process.exit(result.status ?? 1);
  }
}

rmSync(STACK_DIR, { recursive: true, force: true });
mkdirSync(CDN_DIR, { recursive: true });

run("build the manifest tool", "pnpm", ["--filter", "@getaudits/manifest", "build"], { cwd: REPO });

// Output folders are passed relative to the build folder: on Windows the shell would split an
// absolute path that contains a space.
const hostCwd = join(REPO, "web/host");
run("build the host with the fake sign-in", "pnpm", ["exec", "vite", "build", "--outDir", relative(hostCwd, HOST_DIR), "--emptyOutDir"], {
  cwd: hostCwd,
  env: {
    ...process.env,
    VITE_AUTH: "fake",
    VITE_FAKE_ISSUER_URL: `${GATEWAY}/issuer`,
    VITE_API_BASE: "",
  },
});

const remoteCwd = join(REPO, "web/remotes/configuration");
for (const version of VERSIONS) {
  run(`build configuration ${version}`, "pnpm", [
    "exec",
    "vite",
    "build",
    "--outDir",
    relative(remoteCwd, join(CDN_DIR, "remotes/configuration", version)),
    "--emptyOutDir",
  ], {
    cwd: remoteCwd,
    env: { ...process.env, REMOTE_BASE_URL: remoteBase("configuration", version) },
  });
}

const formsCwd = join(REPO, "web/remotes/forms");
run(`build forms ${FORMS_VERSION}`, "pnpm", [
  "exec",
  "vite",
  "build",
  "--outDir",
  relative(formsCwd, join(CDN_DIR, "remotes/forms", FORMS_VERSION)),
  "--emptyOutDir",
], {
  cwd: formsCwd,
  env: { ...process.env, REMOTE_BASE_URL: remoteBase("forms", FORMS_VERSION) },
});

const schedulesCwd = join(REPO, "web/remotes/schedules");
run(`build schedules ${SCHEDULES_VERSION}`, "pnpm", [
  "exec",
  "vite",
  "build",
  "--outDir",
  relative(schedulesCwd, join(CDN_DIR, "remotes/schedules", SCHEDULES_VERSION)),
  "--emptyOutDir",
], {
  cwd: schedulesCwd,
  env: { ...process.env, REMOTE_BASE_URL: remoteBase("schedules", SCHEDULES_VERSION) },
});

const auditsCwd = join(REPO, "web/remotes/audits");
run(`build audits ${AUDITS_VERSION}`, "pnpm", [
  "exec",
  "vite",
  "build",
  "--outDir",
  relative(auditsCwd, join(CDN_DIR, "remotes/audits", AUDITS_VERSION)),
  "--emptyOutDir",
], {
  cwd: auditsCwd,
  env: { ...process.env, REMOTE_BASE_URL: remoteBase("audits", AUDITS_VERSION) },
});

// Feature 006: the actions, reports and notifications remotes, one build each; their
// remotes.json entries come from their own remote.json, as `manifest.mjs add-remote` does.
// Feature 007: the analytics remote the same way; it is listed first, so the host's home opens it.
// Feature 009: the workflows remote (workflows and approvals) and the media remote, the same way.
// Feature 010: the copilot remote (Copilot page and AI settings).
const MODULES = ["actions", "reports", "notifications", "analytics", "workflows", "media", "copilot"];
for (const name of MODULES) {
  const cwd = join(REPO, "web/remotes", name);
  run(`build ${name} ${MODULE_VERSION}`, "pnpm", [
    "exec",
    "vite",
    "build",
    "--outDir",
    relative(cwd, join(CDN_DIR, "remotes", name, MODULE_VERSION)),
    "--emptyOutDir",
  ], {
    cwd,
    env: { ...process.env, REMOTE_BASE_URL: remoteBase(name, MODULE_VERSION) },
  });
}
const moduleEntries = MODULES.filter((name) => name !== "analytics").map((name) => ({
  ...JSON.parse(readFileSync(join(REPO, "web/remotes", name, "remote.json"), "utf8")),
  version: MODULE_VERSION,
  entry: remoteEntry(name, MODULE_VERSION),
}));

const analyticsEntry = {
  ...JSON.parse(readFileSync(join(REPO, "web/remotes/analytics", "remote.json"), "utf8")),
  version: MODULE_VERSION,
  entry: remoteEntry("analytics", MODULE_VERSION),
};

const manifest = {
  schema: 1,
  remotes: [
    analyticsEntry,
    {
      name: "configuration",
      version: VERSIONS[0],
      entry: remoteEntry("configuration", VERSIONS[0]),
      label: "Configuration",
      path: "configuration",
      requires: { anyFeature: ["feat:companies", "feat:locations"], licences: ["FULL"] },
    },
    {
      name: "forms",
      version: FORMS_VERSION,
      entry: remoteEntry("forms", FORMS_VERSION),
      label: "Forms",
      path: "forms",
      requires: { anyFeature: ["feat:checklists"] },
    },
    {
      name: "schedules",
      version: SCHEDULES_VERSION,
      entry: remoteEntry("schedules", SCHEDULES_VERSION),
      label: "Schedules",
      path: "schedules",
      requires: { anyFeature: ["feat:schedules"] },
    },
    {
      name: "audits",
      version: AUDITS_VERSION,
      entry: remoteEntry("audits", AUDITS_VERSION),
      label: "Audits",
      path: "audits",
      requires: { anyFeature: ["feat:audits"] },
    },
    ...moduleEntries,
  ],
};
writeFileSync(join(CDN_DIR, "remotes.json"), `${JSON.stringify(manifest, null, 2)}\n`, "utf8");

// Feature 010 (T13): the scripted model's answers, by kind, so the specs never call a real model
// and do not depend on the order of calls (services/copilot model.py `from_file`).
writeFileSync(COPILOT_SCRIPT, `${JSON.stringify(copilotScript(), null, 2)}\n`, "utf8");

run("recreate the seeded database", "uv", ["run", "python", "tools/local-stack.py", "prepare"], { cwd: REPO });
console.log(`\nStack ready in ${STACK_DIR}`);
