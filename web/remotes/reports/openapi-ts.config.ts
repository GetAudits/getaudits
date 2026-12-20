import { defineConfig } from "@hey-api/openapi-ts";

// Generates three clients from the services' committed OpenAPI files (the contracts, FR-001-14):
// the reports service, the platform service (department names) and the forms service (published
// checklist names for per-checklist report settings). Run `pnpm generate:api`; CI regenerates and
// fails on any difference.
const plugins = ["@hey-api/client-fetch", "@hey-api/typescript", "@hey-api/sdk"];

export default defineConfig([
  { input: "../../../services/reports/openapi.json", output: { path: "src/api/generated/reports" }, plugins },
  { input: "../../../services/platform/openapi.json", output: { path: "src/api/generated/platform" }, plugins },
  { input: "../../../services/forms/openapi.json", output: { path: "src/api/generated/forms" }, plugins },
]);
