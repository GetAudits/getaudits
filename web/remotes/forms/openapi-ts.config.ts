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
  // Where a checklist is used (028 T4): one read-only question to each of five services. Types only:
  // `uses/usesApi.ts` sends them through one client.
  ...["schedules", "audits", "workflows", "notifications", "actions"].map((service) => ({
    input: `../../../services/${service}/openapi.json`,
    output: { path: `src/api/generated/uses/${service}` },
    parser: { filters: { operations: { include: [`GET /api/${service}/checklist-uses/{checklist_id}`] } } },
    plugins: ["@hey-api/typescript"],
  })),
]);
