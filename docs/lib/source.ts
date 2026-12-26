import { llms, loader } from "fumadocs-core/source";
import { lucideIconsPlugin } from "fumadocs-core/source/lucide-icons";
import { metaSchema, pageSchema } from "fumadocs-core/source/schema";
import { defineDocs } from "fumadocs-mdx/macro";

import { siteUrl } from "./site";

const docs = defineDocs({
  dir: "content",
  docs: { schema: pageSchema, postprocess: { includeProcessedMarkdown: true } },
  meta: { schema: metaSchema },
});

export const source = loader(docs.toFumadocsSource(), { baseUrl: "/", plugins: [lucideIconsPlugin()] });

/** The pages as Markdown for AI tools: llms.txt lists them, and /llms.mdx/<page>.md holds one. */
export const docsLlms = llms(source, {
  renderPage: async (page) => `# ${page.data.title} (${page.url})\n\n${await page.data.getText("processed")}`,
  renderUrl: ({ url }) => `${siteUrl}${/\.(md|txt)$/.test(url) ? "/llms.mdx" : ""}${url}`,
});
