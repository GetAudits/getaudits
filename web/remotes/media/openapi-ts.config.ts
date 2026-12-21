import { defineConfig } from "@hey-api/openapi-ts";

// Generates two clients from the services' committed OpenAPI files (the contracts, FR-001-14):
// the media service, and the platform service for department and tag names (009 T10).
// Run `pnpm generate:api`; CI regenerates and fails on any difference.
const plugins = ["@hey-api/client-fetch", "@hey-api/typescript", "@hey-api/sdk"];

export default defineConfig([
  { input: "../../../services/media/openapi.json", output: { path: "src/api/generated/media" }, plugins },
  { input: "../../../services/platform/openapi.json", output: { path: "src/api/generated/platform" }, plugins },
]);
