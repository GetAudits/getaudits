import { defineConfig } from "@hey-api/openapi-ts";

// Generates three clients from the services' committed OpenAPI files (the contracts, FR-001-14):
// the notifications service, the platform service (people, roles, locations and levels to pick)
// and the forms service (published checklists and their questions). Run `pnpm generate:api`; CI
// regenerates and fails on any difference.
const plugins = ["@hey-api/client-fetch", "@hey-api/typescript", "@hey-api/sdk"];

export default defineConfig([
  { input: "../../../services/notifications/openapi.json", output: { path: "src/api/generated/notifications" }, plugins },
  { input: "../../../services/platform/openapi.json", output: { path: "src/api/generated/platform" }, plugins },
  { input: "../../../services/forms/openapi.json", output: { path: "src/api/generated/forms" }, plugins },
]);
