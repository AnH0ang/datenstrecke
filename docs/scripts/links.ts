/** Checks every link between the pages, with its heading. */
import { getTableOfContents } from "fumadocs-core/content/toc";
import { register } from "fumadocs-mdx/node";
import { printErrors, scanURLs, validateFiles } from "next-validate-link";

register();
const { source } = await import("../lib/source");

const pages = await Promise.all(
  source.getPages().map(async (page) => {
    const content = await page.data.getText("raw");
    const hashes = getTableOfContents(content).map((heading) => heading.url.slice(1));
    return { path: page.absolutePath ?? page.path, content, url: page.url, slug: page.slugs, hashes };
  }),
);
const scanned = await scanURLs({
  preset: "next",
  populate: { "[[...slug]]": pages.map(({ slug, hashes }) => ({ value: { slug }, hashes })) },
});
const checked = await validateFiles(pages, {
  scanned,
  markdown: { components: { Card: { attributes: ["href"] } } },
});
printErrors(checked, true);
console.log(`Checked the links of ${pages.length} pages`);
