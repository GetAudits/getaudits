import { defineConfig } from "@hey-api/openapi-ts";

// Generates three clients from the services' committed OpenAPI files (the contracts, FR-001-14):
// the actions service, the platform service (pick lists, department names) and the forms service
// (published checklist names for action settings, 006 T15). Run `pnpm generate:api`;
// CI regenerates and fails on any difference. Action schedule operations (009 T24) get their own
// SDK, loaded only with the Schedules screen, so the SDK in the remote's first load stays small.
const SCHEDULES = "/^[A-Z]+ /api/actions/action-schedules/";
const plugins = ["@hey-api/client-fetch", "@hey-api/typescript", "@hey-api/sdk"];

export default defineConfig([
  {
    input: "../../../services/actions/openapi.json",
    output: { path: "src/api/generated/actions" },
    parser: { filters: { operations: { exclude: [SCHEDULES] } } },
    plugins,
  },
  {
    input: "../../../services/actions/openapi.json",
    output: { path: "src/api/generated/schedules" },
    parser: { filters: { operations: { include: [SCHEDULES] } } },
    plugins,
  },
  { input: "../../../services/platform/openapi.json", output: { path: "src/api/generated/platform" }, plugins },
  { input: "../../../services/forms/openapi.json", output: { path: "src/api/generated/forms" }, plugins },
]);
