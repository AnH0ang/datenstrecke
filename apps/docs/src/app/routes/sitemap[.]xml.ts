import { createFileRoute } from "@tanstack/react-router";

import { SITE, siteUrl } from "@/shared/config";
import { source } from "@/shared/source";

/** The list of pages for search engines. */
export const Route = createFileRoute("/sitemap.xml")({
  server: {
    handlers: {
      GET: () => {
        const addresses = ["", "/privacy", ...source.getPages().map((page) => page.url)];
        const pages = addresses.map((address) => `<url><loc>${SITE}${siteUrl(address)}/</loc></url>`);
        const xml = `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${pages.join("\n")}
</urlset>
`;
        return new Response(xml, { headers: { "content-type": "application/xml" } });
      },
    },
  },
});
