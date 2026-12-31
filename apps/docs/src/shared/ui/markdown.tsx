import { ImageZoom, type ImageZoomProps } from "fumadocs-ui/components/image-zoom";
import { Tab, Tabs } from "fumadocs-ui/components/tabs";
import defaults from "fumadocs-ui/mdx";
import type { MDXComponents } from "mdx/types";

import { Diagram } from "./Diagram";

/** What the pages are made of. A page does not import them. */
export const markdown = {
  ...defaults,
  img: (props) => <ImageZoom {...(props as ImageZoomProps)} />,
  Mermaid: Diagram,
  Tab,
  Tabs,
} satisfies MDXComponents;
