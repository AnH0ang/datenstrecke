// Fails when a page of the built site links to a page, a heading or a file of the site that does not exist.
import { existsSync, globSync, readFileSync } from "node:fs";
import path from "node:path";

const SITE = ".output/public";
const BASE = "/datenstrecke/";
const HOST = "https://anh0ang.github.io";

const pages = new Map<string, string>(
  globSync("**/*.html", { cwd: SITE }).map((file) => [file, readFileSync(path.join(SITE, file), "utf8")]),
);
const headings = new Map(
  [...pages].map(([file, html]) => [file, new Set([...html.matchAll(/ id="([^"]+)"/g)].map((id) => id[1]))]),
);
const decoded = (text: string) => decodeURIComponent(text.replaceAll("&amp;", "&"));

function problem(from: string, address: string): string | undefined {
  const url = new URL(decoded(address), `${HOST}${BASE}${from}`);
  if (url.origin !== HOST) return undefined;
  if (!url.pathname.startsWith(BASE)) return "outside of the site";
  const target = decodeURIComponent(url.pathname.slice(BASE.length));
  const file = [target, path.join(target, "index.html")].find((name) => pages.has(name));
  if (!file) return target && existsSync(path.join(SITE, target)) && path.extname(target) ? undefined : "no such page";
  const heading = decodeURIComponent(url.hash.slice(1));
  return heading && !headings.get(file)?.has(heading) ? "no such heading" : undefined;
}

const broken = new Set<string>();
for (const [file, html] of pages)
  for (const match of html.matchAll(/ (?:href|src|content)="((?:\/|#|https:\/\/anh0ang\.github\.io)[^"]*)"/g)) {
    const address = match[1] ?? "";
    const why = problem(file, address);
    if (why) broken.add(`${file}: ${address} (${why})`);
  }
for (const line of broken) console.error(line);
console.log(`${pages.size} pages, ${broken.size} broken links`);
process.exitCode = broken.size ? 1 : 0;
