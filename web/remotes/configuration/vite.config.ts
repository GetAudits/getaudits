import { federation } from "@module-federation/vite";
import { defineConfig } from "vite";

// Trial config (plan.md, Configuration remote): exposes ./App, takes React, the router, the UI kit
// and the host contract from the host (`import: false`). Assets load from an absolute URL:
// REMOTE_BASE_URL is `https://<origin>/remotes/configuration/<version>/` when deployed.
const base = process.env.REMOTE_BASE_URL ?? "http://localhost:4174/";
const hostProvided = { singleton: true, import: false } as const;

export default defineConfig({
  base,
  oxc: { jsx: { runtime: "automatic" } },
  plugins: [
    federation({
      name: "configuration",
      // No type declarations in the build: they are the TypeScript source tree (deploy rule).
      dts: false,
      filename: "remoteEntry.js",
      exposes: {
        "./App": "./src/App.tsx",
        // Opened by other modules, so a missing choice is added where it is needed (024).
        "./AddLocation": "./src/add/exposed/AddLocation.ts",
        "./AddPersonSeen": "./src/add/exposed/AddPersonSeen.ts",
        "./AddGroupAudit": "./src/add/exposed/AddGroupAudit.ts",
        "./AddDepartment": "./src/add/exposed/AddDepartment.ts",
        "./AddTag": "./src/add/exposed/AddTag.ts",
        "./AddCustomField": "./src/add/exposed/AddCustomField.ts",
      },
      manifest: true,
      shared: {
        react: hostProvided,
        "react-dom": hostProvided,
        "react-router": hostProvided,
        "@getaudits/ui-kit": hostProvided,
        "@getaudits/host-contract": hostProvided,
        // The federation runtime is not shared: sharing it had no effect and a global shim was
        // rejected, so the remote keeps its own copy (about 20 KB gzip; T19 log, risk R2).
      },
    }),
  ],
  build: { target: "es2022", sourcemap: "hidden", minify: true },
  preview: { port: 4174, strictPort: true, cors: true },
});
