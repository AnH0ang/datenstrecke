import { useFumadocsLoader } from "fumadocs-core/source/client";
import { DocsLayout } from "fumadocs-ui/layouts/notebook";
import type { ReactNode } from "react";

import { layout } from "@/shared/ui";

import type { PageTree } from "@/shared/source";
import { sidebar } from "./SidebarButton";

/** The header and the navigation around every page. */
export function DocsFrame({ data, children }: { data: PageTree; children: ReactNode }) {
  const { tree } = useFumadocsLoader(data);
  return (
    <DocsLayout {...layout} nav={{ ...layout.nav, mode: "top" }} slots={{ ...layout.slots, sidebar }} tree={tree}>
      {children}
    </DocsLayout>
  );
}
