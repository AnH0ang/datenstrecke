import { llms, loader, type LoaderPlugin } from "fumadocs-core/source";
import { lucideIconsPlugin } from "fumadocs-core/source/plugins/lucide-icons";

import { DOCS, SITE, sitePath, siteUrl } from "@/shared/config";
import { docs } from "@/shared/content";

import { GROUPS, openapi } from "./openapi";

const API = "reference/api";
const order = Object.values<unknown>(GROUPS);

const navigation: LoaderPlugin = {
  name: "navigation",
  transformPageTree: {
    // The navigation is a part of every page, so it goes without the descriptions that it does not show.
    file: (node) => ({ ...node, description: undefined }),
    folder(node, path) {
      if (path !== API) return node;
      const children = node.children.toSorted((a, b) => order.indexOf(a.name) - order.indexOf(b.name));
      return { ...node, name: "API operations", children };
    },
  },
};

export const source = loader(
  {
    docs: docs.toFumadocsSource(),
    api: await openapi.staticSource({
      baseDir: API,
      groupBy: "tag",
      meta: true,
      slugify: (name) => name.toLowerCase().replace(/[\s_]+/g, "-"),
    }),
  },
  { baseUrl: DOCS, plugins: [lucideIconsPlugin(), openapi.loaderPlugin(), navigation] },
);

/** `llms.txt` and a Markdown copy of each page, for AI tools and for the copy button. */
export const docsLlms = llms(source, {
  renderUrl: (page) => SITE + siteUrl(page.url),
  // A program reads the API from its schema.
  filter: (page) => page.type === "docs",
  renderPage: async (page) => {
    if (page.type !== "docs") return "";
    // The copy of a page ends in `.md`, also if its source is MDX.
    const text = (await page.data.getText("processed")).replace(/(\]\([^)\s]+\.md)x/g, "$1");
    return `# ${page.data.title} (${SITE}${siteUrl(page.url)}/)\n\n${text}`;
  },
});

/** Answers with one of these texts. */
export async function textAnswer({ request }: { request: Request }) {
  return (await docsLlms.serve(sitePath(request))) ?? new Response(null, { status: 404 });
}
