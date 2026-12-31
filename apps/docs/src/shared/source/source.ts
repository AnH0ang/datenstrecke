import { llms, loader } from "fumadocs-core/source";
import { defineDocs } from "fumadocs-mdx/macro";

import { DOCS, SITE, sitePath, siteUrl } from "@/shared/config";

const docs = defineDocs({ dir: "content/docs" });

/** What the browser needs of a page. */
export const docsClient = docs.client();

export const source = loader(docs.toFumadocsSource(), { baseUrl: DOCS });

/** `llms.txt` and a Markdown copy of each page, for AI tools and for the copy button. */
export const docsLlms = llms(source, {
  renderUrl: (page) => SITE + siteUrl(page.url),
  renderPage: async (page) => {
    // The copy of a page ends in `.md`, also if its source is MDX.
    const text = (await page.data.getText("processed")).replace(/(\]\([^)\s]+\.md)x/g, "$1");
    return `# ${page.data.title} (${SITE}${siteUrl(page.url)}/)\n\n${text}`;
  },
});

/** Answers with one of these texts. */
export async function textAnswer({ request }: { request: Request }) {
  return (await docsLlms.serve(sitePath(request))) ?? new Response(null, { status: 404 });
}
