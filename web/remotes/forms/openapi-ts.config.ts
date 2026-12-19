import { defineConfig } from "@hey-api/openapi-ts";

// Generates two clients from the services' committed OpenAPI files (the contracts, FR-001-14):
// the forms service, and the platform service for the tag and department lookups (003 plan A6).
// Run `pnpm generate:api`; CI regenerates and fails on any difference.
export default defineConfig([
  {
    input: "../../../services/forms/openapi.json",
    output: { path: "src/api/generated/forms" },
    plugins: ["@hey-api/client-fetch", "@hey-api/typescript", "@hey-api/sdk"],
  },
  {
    input: "../../../services/platform/openapi.json",
    output: { path: "src/api/generated/platform" },
    plugins: ["@hey-api/client-fetch", "@hey-api/typescript", "@hey-api/sdk"],
  },
]);
