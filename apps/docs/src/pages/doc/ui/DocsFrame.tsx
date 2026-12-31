import { useFumadocsLoader } from "fumadocs-core/source/client";
import { DocsLayout } from "fumadocs-ui/layouts/notebook";
import type { ReactNode } from "react";

import { layout } from "@/shared/ui";

import type { PageTree } from "@/shared/source";
import { sidebar } from "./SidebarButton";

/**
 * The header and the navigation go to the edges of the window, like in the Studio. The text and its headings stand in the
 * middle of the rest, and stay there when somebody closes the navigation.
 */
const FRAME = `
  "header  header      header      header      header"
  "sidebar toc-popover toc-popover toc-popover toc-popover"
  "sidebar .           main        toc         ." 1fr
  / var(--fd-sidebar-col) minmax(0, 1fr) minmax(0, calc(80rem - var(--fd-toc-col))) var(--fd-toc-col) minmax(0, 1fr)`;

/** The header and the navigation around every page. */
export function DocsFrame({ data, children }: { data: PageTree; children: ReactNode }) {
  const { tree } = useFumadocsLoader(data);
  return (
    <DocsLayout
      {...layout}
      nav={{ ...layout.nav, mode: "top" }}
      slots={{ ...layout.slots, sidebar }}
      tree={tree}
      containerProps={{ style: { gridTemplate: FRAME } }}
    >
      {children}
    </DocsLayout>
  );
}
