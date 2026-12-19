import { defineConfig } from "@hey-api/openapi-ts";

// Generates two clients from the services' committed OpenAPI files (the contracts, FR-001-14):
// the actions service, and the platform service for department names. Run `pnpm generate:api`;
// CI regenerates and fails on any difference.
const plugins = ["@hey-api/client-fetch", "@hey-api/typescript", "@hey-api/sdk"];

export default defineConfig([
  { input: "../../../services/actions/openapi.json", output: { path: "src/api/generated/actions" }, plugins },
  { input: "../../../services/platform/openapi.json", output: { path: "src/api/generated/platform" }, plugins },
]);
