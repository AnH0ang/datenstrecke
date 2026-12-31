import { getSlugs } from "fumadocs-core/source";
import type { Root } from "mdast";
import path from "node:path";
import { visit } from "unist-util-visit";
import type { VFile } from "vfile";

const CONTENT = "content/docs";

/** The address of the page in a file below `content/docs`. */
const pageAddress = (file: string) => ["/docs", ...getSlugs(file)].join("/");

/**
 * The pages link to the files of other pages, such as `../build/checks.md#check-types`, which also works on GitHub.
 * On the site, such a link leads to the address of the page.
 */
export function remarkPageLinks() {
  return (tree: Root, file: VFile) => {
    visit(tree, "link", (node) => {
      const [, target, hash = ""] = /^(?!\/|[a-z]+:)([^#]+\.mdx?)(#.*)?$/.exec(node.url) ?? [];
      if (!target) return;
      node.url = pageAddress(path.relative(CONTENT, path.resolve(file.dirname ?? "", target))) + hash;
    });
  };
}
