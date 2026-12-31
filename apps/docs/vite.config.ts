import tailwindcss from "@tailwindcss/vite";
import { tanstackStart } from "@tanstack/react-start/plugin/vite";
import react from "@vitejs/plugin-react";
import { fumadocsMdx } from "fumadocs-mdx/vite";
import { nitro } from "nitro/vite";
import { defineConfig, runnerImport } from "vite";
import { imagetools } from "vite-imagetools";

import { dataAddress, pictureAddress } from "./src/shared/content/addresses.ts";

const { docsLlms, source } = (
  await runnerImport<typeof import("./src/shared/source/source.ts")>("./src/shared/source/source.ts", {
    plugins: [fumadocsMdx()],
    resolve: { tsconfigPaths: true },
  })
).module;
const pages = source.getPages();
const texts = pages.filter((page) => page.type === "docs");

export default defineConfig({
  server: { port: 5174, strictPort: true },
  resolve: { tsconfigPaths: true, alias: { tslib: "tslib/tslib.es6.js" } },
  plugins: [
    fumadocsMdx(),
    // Makes the pictures of the start page from the ones of the documentation, by what stands behind their name.
    imagetools(),
    tailwindcss(),
    tanstackStart({
      router: { entry: "app/router", routesDirectory: "app/routes", generatedRouteTree: "app/routeTree.gen.ts" },
      // Every page becomes a file, and there is no server. The list below names them all. Following the links as well
      // writes a page once for each heading that a link points at, and two writes at a time can cut the file off.
      prerender: { enabled: true, crawlLinks: false },
      pages: [
        { path: "/404", prerender: { autoSubfolderIndex: false } },
        { path: "/imprint" },
        { path: "/privacy" },
        // Where the pages were before they moved to /docs.
        ...texts.map(({ slugs }) => ({ path: `/${slugs.join("/")}` })),
        ...pages.map(({ url }) => ({ path: url })),
      ],
    }),
    react(),
    // TanStack Start reads every answer as text, which breaks pictures, so Nitro writes these files. It also builds a
    // server, which only the build itself uses: GitHub Pages gets `.output/public`.
    nitro({
      prerender: {
        routes: [
          ...texts.map(({ slugs }) => pictureAddress(slugs)),
          ...pages.map(({ slugs }) => dataAddress(slugs)),
          "/navigation.json",
          "/openapi.json",
          "/search.json",
          "/sitemap.xml",
          ...(await docsLlms.files()),
        ],
      },
    }),
  ],
});
