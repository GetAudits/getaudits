import { defineConfig } from "vitest/config";

export default defineConfig({
  esbuild: { jsx: "automatic" },
  test: {
    environment: "jsdom",
    setupFiles: ["./tests/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}", "tests/**/*.test.{ts,tsx}"],
    // Vitest blanks CSS imports by default, `?raw` included; the contrast and kit.css tests read the files.
    css: { include: [/(tokens|kit|menu|phone|card|charts|chooser|reorder|stepper)\.css/] },
  },
});
