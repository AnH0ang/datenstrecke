import tailwindcss from "@tailwindcss/vite";
import { tanstackRouter } from "@tanstack/router-plugin/vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

export default defineConfig({
  // Django serves the page and the built files, and the proxy sends this path to Vite in development.
  base: "/static/studio/",
  plugins: [tanstackRouter({ autoCodeSplitting: true }), react(), tailwindcss()],
  resolve: {
    alias: [
      { find: /^@\//, replacement: fileURLToPath(new URL("./src/", import.meta.url)) },
      // monaco-worker-manager, which monaco-yaml needs, still imports from the folder of older Monaco versions.
      { find: /^monaco-editor\/esm\/vs\//, replacement: "monaco-editor/" },
    ],
  },
  server: { port: 5173, strictPort: true, allowedHosts: true },
  // Found only once a file is opened, which would reload the page.
  optimizeDeps: { include: ["monaco-yaml/yaml.worker", "elkjs/lib/elk-api"] },
  build: {
    target: "es2023",
    chunkSizeWarningLimit: 4000,
    manifest: "manifest.json",
    rolldownOptions: { input: "src/app/main.tsx" },
  },
  test: {
    include: ["src/**/*.test.{ts,tsx}"],
    // Only the logic. Playwright tests the components, and its runs are not measured.
    coverage: {
      include: ["src/**/{model,lib}/**/*.{ts,tsx}"],
      reporter: ["text", "html"],
      thresholds: { statements: 70, branches: 67, functions: 62, lines: 72 },
    },
  },
});
