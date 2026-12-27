import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  // The path on GitHub Pages.
  base: "/datenstrecke/",
  plugins: [react(), tailwindcss()],
  // The logo and the colours lie outside of this folder.
  server: { port: 5174, strictPort: true, fs: { allow: [".."] } },
  // The documentation is published next to it, and has a folder `assets` of its own.
  build: { target: "es2023", assetsDir: "website" },
});
