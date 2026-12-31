import { remarkDirectiveAdmonition, remarkMdxMermaid } from "fumadocs-core/mdx-plugins";
import { defineConfig } from "fumadocs-mdx/config";
import remarkDirective from "remark-directive";

import { remarkPageLinks } from "./src/shared/source/remark-page-links.ts";

export default defineConfig({
  mdxOptions: {
    remarkPlugins: (preset) => [
      remarkDirective,
      ...preset,
      remarkDirectiveAdmonition,
      remarkMdxMermaid,
      remarkPageLinks,
    ],
  },
});
