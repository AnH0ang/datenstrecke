import { SITE, sitePath, siteUrl } from "@/shared/config";
import { source } from "@/shared/source";

/**
 * Stands where a page was before the documentation moved to `/docs`, because older releases link there. GitHub Pages
 * has no redirects, so the page leads on by itself, and keeps the heading that a link points at.
 */
export function movedAnswer({ request }: { request: Request }) {
  const page = source.getPage(sitePath(request).split("/").filter(Boolean));
  // The pages of the API are newer than the move.
  if (page?.type !== "docs") return new Response(null, { status: 404 });
  const address = siteUrl(`${page.url}/`);
  const html = `<!doctype html>
<html lang="en">
<meta charset="utf-8">
<title>${page.data.title}</title>
<link rel="canonical" href="${SITE}${address}">
<script>location.replace("${address}" + location.hash)</script>
<p>This page is now at <a href="${address}">${address}</a>.</p>
</html>
`;
  return new Response(html, { headers: { "content-type": "text/html; charset=utf-8" } });
}
