import { createFileRoute } from "@tanstack/react-router";

import { DocPage, pageGet, schemaGet } from "@/pages/doc";
import { SITE, siteUrl } from "@/shared/config";
import { docsClient } from "@/shared/content";

export const Route = createFileRoute("/docs/$")({
  loader: async ({ params }) => {
    const page = await pageGet(params._splat ?? "");
    await (page.kind === "api" ? schemaGet() : docsClient.getPage(page.path)?.preload());
    return page;
  },
  head: ({ loaderData: page }) => ({
    meta: page && [
      { title: `${page.title} - datenstrecke` },
      { name: "description", content: page.description },
      { property: "og:title", content: page.title },
      { property: "og:description", content: page.description },
      { property: "og:image", content: SITE + siteUrl(page.picture) },
    ],
    links: page && [{ rel: "canonical", href: `${SITE}${siteUrl(page.url)}/` }],
  }),
  component: () => <DocPage {...Route.useLoaderData()} />,
});
