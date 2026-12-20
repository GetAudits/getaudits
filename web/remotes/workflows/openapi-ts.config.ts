import { defineConfig } from "@hey-api/openapi-ts";

// Generates three clients from the services' committed OpenAPI files (the contracts, FR-001-14):
// the workflows service; the platform service for the workflow picks (companies, locations,
// people, roles, departments; 009 T5); and the forms service for published checklists.
// Run `pnpm generate:api`; CI regenerates and fails on any difference.
const plugins = ["@hey-api/client-fetch", "@hey-api/typescript", "@hey-api/sdk"];

export default defineConfig([
  { input: "../../../services/workflows/openapi.json", output: { path: "src/api/generated/workflows" }, plugins },
  { input: "../../../services/platform/openapi.json", output: { path: "src/api/generated/platform" }, plugins },
  { input: "../../../services/forms/openapi.json", output: { path: "src/api/generated/forms" }, plugins },
]);
