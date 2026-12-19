import { defineConfig } from "@hey-api/openapi-ts";

// Generates the API clients from the services' committed OpenAPI files (the contracts,
// FR-001-14): the platform service, and the forms service for checklist lookups and department
// membership (002 plan A17, A18). Run `pnpm generate:api`; CI regenerates and fails on any
// difference.
export default defineConfig([
  {
    input: "../../../services/platform/openapi.json",
    output: { path: "src/api/generated" },
    plugins: ["@hey-api/client-fetch", "@hey-api/typescript", "@hey-api/sdk"],
  },
  {
    input: "../../../services/forms/openapi.json",
    output: { path: "src/api/forms/generated" },
    plugins: ["@hey-api/client-fetch", "@hey-api/typescript", "@hey-api/sdk"],
  },
]);
