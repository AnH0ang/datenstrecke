import tailwindcss from "@tailwindcss/vite";
import { tanstackStart } from "@tanstack/react-start/plugin/vite";
import react from "@vitejs/plugin-react";
import { getSlugs } from "fumadocs-core/source";
import { fumadocsMdx } from "fumadocs-mdx/vite";
import { nitro } from "nitro/vite";
import { globSync } from "node:fs";
import { defineConfig, runnerImport } from "vite";
import { imagetools } from "vite-imagetools";

import { CONTENT, dataAddress, pictureAddress } from "./src/shared/source/addresses.ts";

const files = globSync("**/*.{md,mdx}", { cwd: CONTENT });
const pages = files.map((file) => getSlugs(file));
const { docsLlms } = (
  await runnerImport<typeof import("./src/shared/source/source.ts")>("./src/shared/source/source.ts", {
    plugins: [fumadocsMdx()],
    resolve: { tsconfigPaths: true },
  })
).module;

export default defineConfig({
  // The address on GitHub Pages is https://anh0ang.github.io/datenstrecke/.
  base: "/datenstrecke/",
  server: { port: 5174, strictPort: true },
  resolve: { tsconfigPaths: true, alias: { tslib: "tslib/tslib.es6.js" } },
  plugins: [
    fumadocsMdx(),
    // Makes the pictures of the start page from the ones of the documentation, by what stands behind their name.
    imagetools(),
    tailwindcss(),
    tanstackStart({
      router: { entry: "app/router", routesDirectory: "app/routes", generatedRouteTree: "app/routeTree.gen.ts" },
      // Every page becomes a file, and there is no server.
      prerender: { enabled: true, crawlLinks: true },
      pages: [
        { path: "/docs" },
        { path: "/404", prerender: { autoSubfolderIndex: false } },
        // Where the pages were before they moved to /docs.
        ...pages.map((slugs) => ({ path: `/${slugs.join("/")}` })),
      ],
    }),
    react(),
    // TanStack Start reads every answer as text, which breaks pictures, so Nitro writes these files. It also builds a
    // server, which only the build itself uses: GitHub Pages gets `.output/public`.
    nitro({
      prerender: {
        routes: [
          ...pages.map(pictureAddress),
          ...files.map(dataAddress),
          "/navigation.json",
          "/search.json",
          "/sitemap.xml",
          ...(await docsLlms.files()),
        ],
      },
    }),
  ],
});
