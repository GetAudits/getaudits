import { defineConfig } from "vite";

// `pnpm dev`: the remote's App inside the stub host, without federation (001 plan A17).
export default defineConfig({
  root: "dev",
  oxc: { jsx: { runtime: "automatic" } },
  server: { port: 5187, strictPort: true },
});
