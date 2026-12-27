import { existsSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";

// Fails when the start page of the built site links to a page or a file that the site doesn't have.
const [site = "site"] = process.argv.slice(2);
const BASE = "/datenstrecke/";
const html = readFileSync(join(site, "index.html"), "utf8");
const links = [...html.matchAll(/(?:href|src|srcSet)="([^"#]+)/g)].map(([, link = ""]) => link);

const exists = (path: string) =>
  existsSync(path) && (!statSync(path).isDirectory() || existsSync(join(path, "index.html")));
const own = [...new Set(links)].filter((link) => link.startsWith(BASE));
const broken = own.filter((link) => !exists(join(site, link.slice(BASE.length))));

if (!own.length || broken.length) {
  console.error(own.length ? `Broken links on the start page:\n  ${broken.join("\n  ")}` : "Found no links to check");
  process.exit(1);
}
console.log(`${own.length} links of the start page lead somewhere`);
