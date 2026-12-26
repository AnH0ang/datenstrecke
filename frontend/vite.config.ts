import tailwindcss from "@tailwindcss/vite";
import { tanstackRouter } from "@tanstack/router-plugin/vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

export default defineConfig({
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
  build: { target: "es2023", chunkSizeWarningLimit: 4000 },
  test: { include: ["src/**/*.test.{ts,tsx}"] },
});
