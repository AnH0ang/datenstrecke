import { defineCollections, defineDocs } from "fumadocs-mdx/macro";

export const docs = defineDocs({ dir: "content/docs", docs: { lastModified: true } });

/** What the browser needs of a page. */
export const docsClient = docs.client();

/** The imprint and the privacy policy, which are no part of the documentation. */
const legal = defineCollections({ type: "doc", dir: "content/legal" });

export const legalClient = legal.client();
