import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "electron-vite";

export default defineConfig({
  main: { build: { outDir: "dist/main" } },
  // A page in the sandbox takes only a script in the old format.
  preload: {
    build: { outDir: "dist/preload", rolldownOptions: { output: { format: "cjs", entryFileNames: "[name].cjs" } } },
  },
  renderer: { build: { outDir: "dist/renderer" }, plugins: [react(), tailwindcss()] },
});
