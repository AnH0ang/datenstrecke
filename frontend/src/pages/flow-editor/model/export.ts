import { t } from "@lingui/core/macro";

import { download, pngOf } from "@/shared/lib/download";

export const EXPORTS = {
  png: t`Picture (PNG)`,
  svg: t`Picture (SVG)`,
  html: t`Document (HTML)`,
} as const;
export type Export = keyof typeof EXPORTS;

/** Saves what is on the canvas, or what is written about it. `page` is asked for only when it is needed. */
export async function exportSave(kind: Export, name: string, picture: string, page: (picture: string) => string) {
  const content =
    kind === "png"
      ? await pngOf(picture)
      : kind === "svg"
        ? new Blob([picture], { type: "image/svg+xml" })
        : new Blob([page(picture)], { type: "text/html" });
  download(`${name}.${kind}`, content);
}
