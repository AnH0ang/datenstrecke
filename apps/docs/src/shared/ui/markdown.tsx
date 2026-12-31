import { Kbd } from "@datenstrecke/ui/components/kbd";
import { ImageZoom, type ImageZoomProps } from "fumadocs-ui/components/image-zoom";
import defaults from "fumadocs-ui/mdx";
import type { MDXComponents } from "mdx/types";

import { LinkCard, LinkCards } from "./Cards";
import { MarkdownCode } from "./CodeBlock";
import { Diagram } from "./Diagram";
import { Note, NoteText, NoteTitle } from "./Note";
import { codeTabs, Tab, Tabs } from "./Tabs";

/** What the pages are made of. A page does not import them. */
export const markdown = {
  ...defaults,
  ...codeTabs,
  CalloutContainer: Note,
  CalloutTitle: NoteTitle,
  CalloutDescription: NoteText,
  Card: LinkCard,
  Cards: LinkCards,
  Mermaid: Diagram,
  Tab,
  Tabs,
  img: (props) => <ImageZoom {...(props as ImageZoomProps)} className="rounded-lg border shadow-md" />,
  kbd: Kbd,
  pre: MarkdownCode,
} satisfies MDXComponents;
