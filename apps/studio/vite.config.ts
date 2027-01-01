import { lingui } from "@lingui/vite-plugin";
import tailwindcss from "@tailwindcss/vite";
import { tanstackRouter } from "@tanstack/router-plugin/vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

export default defineConfig({
  // Django serves the page and the built files, and the proxy sends this path to Vite in development.
  base: "/static/studio/",
  plugins: [
    tanstackRouter({ autoCodeSplitting: true }),
    react(),
    lingui({ macroTransform: true, failOnMissing: "catalog", failOnCompileError: true }),
    tailwindcss(),
  ],
  resolve: {
    alias: [
      { find: /^@\//, replacement: fileURLToPath(new URL("./src/", import.meta.url)) },
      // monaco-worker-manager, which monaco-yaml needs, still imports from the folder of older Monaco versions.
      { find: /^monaco-editor\/esm\/vs\//, replacement: "monaco-editor/" },
    ],
  },
  server: { port: 5173, strictPort: true, allowedHosts: true },
  // Found only once a file is opened, which would reload the page.
  optimizeDeps: { include: ["monaco-yaml/yaml.worker", "monaco-editor/nls/lang/de", "elkjs/lib/elk-api"] },
  build: {
    target: "es2023",
    chunkSizeWarningLimit: 4000,
    manifest: "manifest.json",
    // The code is public anyway. With them, an error that a browser reports says where it is in the source.
    sourcemap: true,
    rolldownOptions: { input: "src/app/main.tsx" },
  },
  test: {
    setupFiles: ["src/app/test-setup.ts"],
    projects: [
      // Nearly all of the time went into loading the same modules again for each file. Here a worker loads them once.
      {
        extends: true,
        test: {
          name: "shared",
          isolate: false,
          include: ["src/**/*.test.{ts,tsx}"],
          exclude: ["src/**/*.isolated.test.{ts,tsx}"],
        },
      },
      // What mocks a module, or loads it in another language, needs modules of its own.
      { extends: true, test: { name: "isolated", include: ["src/**/*.isolated.test.{ts,tsx}"] } },
    ],
  },
});
