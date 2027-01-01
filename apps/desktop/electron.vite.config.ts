import { lingui } from "@lingui/vite-plugin";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "electron-vite";

const texts = lingui({ macroTransform: true, failOnMissing: "catalog", failOnCompileError: true });

export default defineConfig({
  main: { build: { outDir: "dist/main" }, plugins: [texts] },
  // A page in the sandbox takes only a script in the old format.
  preload: {
    build: {
      outDir: "dist/preload",
      rolldownOptions: {
        input: ["src/preload/connect.ts", "src/preload/studio.ts"],
        output: { format: "cjs", entryFileNames: "[name].cjs" },
      },
    },
  },
  renderer: { build: { outDir: "dist/renderer" }, plugins: [react(), texts, tailwindcss()] },
});
