import { defineConfig } from "vite";

// Bundles the tool (and the manifest validator from @getaudits/host-contract) into one ES module
// for Node; bin/manifest.mjs imports it.
export default defineConfig({
  build: {
    ssr: "src/index.ts",
    outDir: "dist",
    emptyOutDir: true,
    target: "node22",
    rollupOptions: { output: { entryFileNames: "index.js" } },
  },
});
