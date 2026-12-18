import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { defineConfig } from "vite";

// react-router 7 exports only its development build (extra checks and warnings); production
// builds point at the production build it also ships.
const require = createRequire(import.meta.url);
const reactRouterProd = join(
  dirname(require.resolve("react-router/package.json")),
  "dist/production/index.mjs",
);

// Federation (T17) is added here. `VITE_AUTH=fake` is for local runs and tests only; any other
// value, or none, builds the Cognito sign-in, and the build script then checks that no fake
// sign-in code reached the bundle.
export default defineConfig(({ mode }) => ({
  oxc: { jsx: { runtime: "automatic" } },
  resolve: {
    alias: mode === "production" ? [{ find: /^react-router$/, replacement: reactRouterProd }] : [],
  },
  build: { target: "es2022", sourcemap: true },
  server: { port: 5173, strictPort: true },
  preview: { port: 4173, strictPort: true },
}));
