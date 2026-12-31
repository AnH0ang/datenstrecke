import { remarkDirectiveAdmonition, remarkMdxMermaid, remarkSteps } from "fumadocs-core/mdx-plugins";
import { defineConfig } from "fumadocs-mdx/config";
import remarkDirective from "remark-directive";

import { remarkPageLinks } from "./src/shared/content/remark-page-links.ts";
import { remarkPictures } from "./src/shared/content/remark-pictures.ts";

export default defineConfig({
  mdxOptions: {
    remarkPlugins: (preset) => [
      remarkDirective,
      remarkPictures,
      ...preset,
      remarkDirectiveAdmonition,
      remarkMdxMermaid,
      remarkSteps,
      remarkPageLinks,
    ],
  },
});
