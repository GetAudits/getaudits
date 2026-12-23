import { federation } from "@module-federation/vite";
import { defineConfig } from "vite";

// Production build of the remote, as the other remotes: it exposes ./App and takes React, the
// router, the UI kit and the host contract from the host (`import: false`), so it bundles none of
// them. Assets load from an absolute URL: REMOTE_BASE_URL is
// `https://<origin>/remotes/<name>/<version>/` when deployed.
const base = process.env.REMOTE_BASE_URL ?? "http://localhost:4179/";
const hostProvided = { singleton: true, import: false } as const;

export default defineConfig({
  base,
  oxc: { jsx: { runtime: "automatic" } },
  plugins: [
    federation({
      name: "actions",
      // No type declarations in the build: they are the TypeScript source tree (deploy rule).
      dts: false,
      filename: "remoteEntry.js",
      exposes: {
        "./App": "./src/App.tsx",
        "./RaiseAction": "./src/raise/RaiseAction.tsx",
        "./AssigneePage": "./src/public/AssigneeEntry.tsx",
      },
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
  preview: { port: 4179, strictPort: true, cors: true },
});
