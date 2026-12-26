import { ImageZoom, type ImageZoomProps } from "fumadocs-ui/components/image-zoom";
import defaultMdxComponents from "fumadocs-ui/mdx";
import type { MDXComponents } from "mdx/types";

import { Mermaid } from "./mermaid";

export const mdxComponents = {
  ...defaultMdxComponents,
  img: (props) => <ImageZoom {...(props as ImageZoomProps)} />,
  Mermaid,
} satisfies MDXComponents;
