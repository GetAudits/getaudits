import { defineConfig } from "@hey-api/openapi-ts";

// Generates the analytics service client from its committed OpenAPI file (the contract,
// FR-001-14). The filter bar's lists come from the analytics service too (`/options`), so the
// remote needs no platform or forms client. The copilot client gives the AI insights tab's
// types (010 T12). Run `pnpm generate:api`; CI regenerates and fails on any difference.
export default defineConfig([
  {
    input: "../../../services/analytics/openapi.json",
    output: { path: "src/api/generated/analytics" },
    plugins: ["@hey-api/client-fetch", "@hey-api/typescript", "@hey-api/sdk"],
  },
  {
    input: "../../../services/copilot/openapi.json",
    output: { path: "src/api/generated/copilot" },
    plugins: ["@hey-api/client-fetch", "@hey-api/typescript", "@hey-api/sdk"],
  },
]);
