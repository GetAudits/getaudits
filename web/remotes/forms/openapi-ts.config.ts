import { defineConfig } from "@hey-api/openapi-ts";

// Generates three clients from the services' committed OpenAPI files (the contracts, FR-001-14):
// the forms service, the platform service for the tag and department lookups (003 plan A6), and
// the copilot service for Create with AI and Convert document (010 T11).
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
  {
    input: "../../../services/copilot/openapi.json",
    output: { path: "src/api/generated/copilot" },
    plugins: ["@hey-api/client-fetch", "@hey-api/typescript", "@hey-api/sdk"],
  },
]);
