import { federation } from "@module-federation/vite";
import { defineConfig } from "vite";

// Production build of the remote, with the config proven in the trial build (plan.md,
// Configuration remote): it exposes ./App and takes React, the router, the UI kit and the host
// contract from the host (`import: false`), so it bundles none of them. Assets must load from an
// absolute URL: REMOTE_BASE_URL is `https://<origin>/remotes/<name>/<version>/` when deployed.
const base = process.env.REMOTE_BASE_URL ?? "http://localhost:4176/";
const hostProvided = { singleton: true, import: false } as const;

export default defineConfig({
  base,
  oxc: { jsx: { runtime: "automatic" } },
  plugins: [
    federation({
      name: "forms",
      // No type declarations in the build: they are the TypeScript source tree (deploy rule).
      dts: false,
      filename: "remoteEntry.js",
      exposes: { "./App": "./src/App.tsx", "./UseAiDraft": "./src/ai/UseAiDraft.tsx", "./AddChecklist": "./src/library/exposed/AddChecklist.ts" },
      manifest: true,
      shared: {
        react: hostProvided,
        "react-dom": hostProvided,
        "react-router": hostProvided,
        "@getaudits/ui-kit": hostProvided,
        "@getaudits/host-contract": hostProvided,
      },
    }),
  ],
  build: { target: "es2022", sourcemap: "hidden", minify: true },
  preview: { port: 4176, strictPort: true, cors: true },
});
