import { remarkMdxMermaid } from "fumadocs-core/mdx-plugins";
import { defineConfig } from "fumadocs-mdx/config";

export default defineConfig({
  mdxOptions: {
    remarkPlugins: [remarkMdxMermaid],
    // A page names a picture /images/name.png. The build imports it from here, so a missing one is an error.
    remarkImageOptions: { publicDir: process.cwd() },
  },
});
