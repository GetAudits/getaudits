import { defineConfig } from "@hey-api/openapi-ts";

// Generates the joining service's client from its committed OpenAPI file, and the platform's for
// roles, licences and locations. Run `pnpm generate:api`; CI regenerates and fails on any difference.
const plugins = ["@hey-api/client-fetch", "@hey-api/typescript", "@hey-api/sdk"] as const;

export default defineConfig([
  { input: "../../../services/joining/openapi.json", output: { path: "src/api/generated/joining" }, plugins: [...plugins] },
  {
    input: "../../../services/platform/openapi.json",
    output: { path: "src/api/generated/platform" },
    // Only the lists the forms choose from.
    parser: { filters: { operations: { include: ["GET /api/platform/roles", "GET /api/platform/locations", "GET /api/platform/licence-seats"] } } },
    plugins: [...plugins],
  },
]);
