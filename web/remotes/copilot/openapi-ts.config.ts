import { defineConfig } from "@hey-api/openapi-ts";

// Generates the copilot service client from its committed OpenAPI file (the contract, FR-001-14).
// Run `pnpm generate:api`; CI regenerates and fails on any difference. Saving a draft goes
// through the forms remote's `UseAiDraft` module, so this remote needs no forms client.
const plugins = ["@hey-api/client-fetch", "@hey-api/typescript", "@hey-api/sdk"];

export default defineConfig([
  { input: "../../../services/copilot/openapi.json", output: { path: "src/api/generated/copilot" }, plugins },
]);
