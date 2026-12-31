import { useFumadocsLoader } from "fumadocs-core/source/client";
import { DocsLayout } from "fumadocs-ui/layouts/notebook";
import type { ReactNode } from "react";

import { layout } from "@/shared/ui";

import type { PageTree } from "../api/page";

/** The header and the navigation around every page. */
export function DocsFrame({ data, children }: { data: PageTree; children: ReactNode }) {
  const { tree } = useFumadocsLoader(data);
  return (
    <DocsLayout {...layout} nav={{ ...layout.nav, mode: "top" }} tree={tree}>
      {children}
    </DocsLayout>
  );
}
