import { type RefObject, useEffect } from "react";

import { useAppearance, useDark } from "@/shared/lib/appearance";
import { hexOf } from "@/shared/lib/color";

import { monaco } from "./monaco";

/** Monaco takes no classes, so its host has them, and the editor gets what the browser makes of them there. */
export const HOST =
  "h-full min-h-0 w-full bg-card font-mono text-[0.8125rem] leading-5 text-muted-foreground/80 dark:bg-secondary-background";

export function typeOf(host: HTMLElement) {
  const { fontFamily, fontSize, lineHeight } = getComputedStyle(host);
  return { fontFamily, fontSize: Number.parseFloat(fontSize), lineHeight: Number.parseFloat(lineHeight) };
}

/** All editors of the page share one theme, which follows the appearance settings. */
export function useEditorTheme(host: RefObject<HTMLElement | null>) {
  const dark = useDark();
  const palette = useAppearance((state) => state.palette);
  useEffect(() => {
    if (!host.current) return;
    const { backgroundColor, color } = getComputedStyle(host.current);
    monaco.editor.defineTheme("studio", {
      base: dark ? "vs-dark" : "vs",
      inherit: true,
      rules: [],
      colors: {
        "editor.background": hexOf(backgroundColor),
        "editorLineNumber.foreground": hexOf(backgroundColor, color),
      },
    });
    monaco.editor.setTheme("studio");
  }, [host, dark, palette]);
}
