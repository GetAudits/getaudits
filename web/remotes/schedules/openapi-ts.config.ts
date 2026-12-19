import { defineConfig } from "@hey-api/openapi-ts";

// Generates three clients from the services' committed OpenAPI files (the contracts, FR-001-14):
// the schedules service, the platform service (companies, locations, tags, users) and the forms
// service (published checklists), used to resolve picks before saving (004 plan A6).
// Run `pnpm generate:api`; CI regenerates and fails on any difference.
const plugins = ["@hey-api/client-fetch", "@hey-api/typescript", "@hey-api/sdk"];

export default defineConfig([
  { input: "../../../services/schedules/openapi.json", output: { path: "src/api/generated/schedules" }, plugins },
  { input: "../../../services/platform/openapi.json", output: { path: "src/api/generated/platform" }, plugins },
  { input: "../../../services/forms/openapi.json", output: { path: "src/api/generated/forms" }, plugins },
]);
