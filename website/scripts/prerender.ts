import { readFile, writeFile } from "node:fs/promises";

// Puts the page into dist/index.html, so that search engines, link previews and readers without JavaScript get it.
const ORIGIN = "https://anh0ang.github.io";
const file = new URL("../dist/index.html", import.meta.url);
const { render } = await import(new URL("../node_modules/.prerender/prerender.js", import.meta.url).href);

const html = await readFile(file, "utf8");
const done = html
  .replace("<!--page-->", render)
  // The picture of a link preview needs its full address.
  .replace(/(property="og:image" content=")\//, `$1${ORIGIN}/`);
if (done.includes("<!--page-->") || !done.includes(`content="${ORIGIN}/datenstrecke/website/`)) {
  throw new Error("dist/index.html has no place for the page or for its picture");
}
await writeFile(file, done);
