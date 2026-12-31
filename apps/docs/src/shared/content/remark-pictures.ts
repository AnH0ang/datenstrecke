import type { Image, PhrasingContent, Root } from "mdast";
import { readFileSync } from "node:fs";
import path from "node:path";
import { SKIP, visit } from "unist-util-visit";
import type { VFile } from "vfile";

/** The width and the height of a PNG file, as its header says. */
function ratio(file: string) {
  const header = readFileSync(file);
  return `${header.readUInt32BE(16)} / ${header.readUInt32BE(20)}`;
}

const inMode = (mode: "light" | "dark", size: string, picture: Image): PhrasingContent => ({
  type: "mdxJsxTextElement",
  name: "Picture",
  attributes: [
    { type: "mdxJsxAttribute", name: "mode", value: mode },
    { type: "mdxJsxAttribute", name: "ratio", value: size },
  ],
  children: [picture],
});

/**
 * Every picture exists twice: a page names `images/inbox.png`, and `images/inbox-dark.png` is the same in the dark mode.
 * The page gets both, and the style sheet decides which one shows, because only the browser knows the mode.
 */
export function remarkPictures() {
  return (tree: Root, file: VFile) => {
    visit(tree, "image", (node, index, parent) => {
      if (!parent || index === undefined) return undefined;
      const size = ratio(path.resolve(file.dirname ?? "", node.url));
      // Without a position, the dark one stays out of the Markdown copy of the page.
      const dark: Image = { ...node, url: node.url.replace(/\.png$/, "-dark.png"), position: undefined };
      parent.children.splice(index, 1, inMode("light", size, node), inMode("dark", size, dark));
      return [SKIP, index + 2];
    });
  };
}
