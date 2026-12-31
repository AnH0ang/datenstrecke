import { defineDocs } from "fumadocs-mdx/macro";

export const docs = defineDocs({ dir: "content/docs", docs: { lastModified: true } });

/** What the browser needs of a page. */
export const docsClient = docs.client();
