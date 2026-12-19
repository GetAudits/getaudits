import { defineConfig } from "@hey-api/openapi-ts";

// Generates two clients from the services' committed OpenAPI files (the contracts, FR-001-14):
// the audits service, and the platform service for the start screen's picks and department names
// (005 plan A8), and the actions service for the actions on each question (006 T17). Run
// `pnpm generate:api`; CI regenerates and fails on any difference.
const plugins = ["@hey-api/client-fetch", "@hey-api/typescript", "@hey-api/sdk"];

export default defineConfig([
  { input: "../../../services/audits/openapi.json", output: { path: "src/api/generated/audits" }, plugins },
  { input: "../../../services/platform/openapi.json", output: { path: "src/api/generated/platform" }, plugins },
  { input: "../../../services/actions/openapi.json", output: { path: "src/api/generated/actions" }, plugins },
]);
