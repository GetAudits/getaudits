import { defineConfig } from "@hey-api/openapi-ts";

// Generates the platform API client from the service's committed OpenAPI file (the contract,
// FR-001-14). Run `pnpm generate:api`; CI regenerates and fails on any difference.
export default defineConfig({
  input: "../../../services/platform/openapi.json",
  output: { path: "src/api/generated" },
  plugins: ["@hey-api/client-fetch", "@hey-api/typescript", "@hey-api/sdk"],
});
