import tailwindcss from "@tailwindcss/vite";
import { tanstackRouter } from "@tanstack/router-plugin/vite";
import react from "@vitejs/plugin-react";
import laravel from "laravel-vite-plugin";
import { fileURLToPath } from "node:url";
import { loadEnv } from "vite";
import { defineConfig } from "vitest/config";

export default defineConfig(({ mode }) => ({
  plugins: [
    laravel({ input: "resources/js/app/main.tsx", refresh: ["resources/views/**"] }),
    tanstackRouter({ autoCodeSplitting: true }),
    react(),
    tailwindcss(),
  ],
  resolve: {
    alias: [
      { find: /^@\//, replacement: fileURLToPath(new URL("./resources/js/", import.meta.url)) },
      // monaco-worker-manager, which monaco-yaml needs, still imports from the folder of older Monaco versions.
      { find: /^monaco-editor\/esm\/vs\//, replacement: "monaco-editor/" },
    ],
  },
  server: {
    // The proxy reaches this machine from its container over IPv4, and `localhost` can mean IPv6 alone.
    host: "127.0.0.1",
    port: Number(process.env.VITE_PORT ?? 5173),
    strictPort: true,
    allowedHosts: true,
    // The proxy sends the files of Vite from the origin of the page, because a browser starts no worker from another.
    origin: loadEnv(mode, process.cwd(), "APP_").APP_URL,
    // Under a path that the proxy knows to be of Vite.
    hmr: { path: "/@vite/hmr" },
    // The pages in the reports of Playwright are not the ones of the Studio.
    watch: { ignored: ["**/tests/e2e/**", "**/target/**", "**/storage/**"] },
  },
  // Found only once a file is opened, which would reload the page.
  optimizeDeps: { include: ["monaco-yaml/yaml.worker", "elkjs/lib/elk-api"] },
  build: { target: "es2023", chunkSizeWarningLimit: 4000 },
  test: { include: ["resources/js/**/*.test.{ts,tsx}"] },
}));
