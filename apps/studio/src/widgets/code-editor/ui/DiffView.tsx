import { cn } from "cn";
import { useEffect, useRef } from "react";

import { useTheme } from "@/shared/lib/theme";

import { languageOf, monaco, OPTIONS } from "../model/monaco";

type Props = { path: string; before: string; after: string; className?: string };

export default function DiffView({ path, before, after, className }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const { dark } = useTheme();
  useEffect(() => {
    if (!host.current) return;
    const language = languageOf(path);
    const [original, modified] = [
      monaco.editor.createModel(before, language),
      monaco.editor.createModel(after, language),
    ];
    const editor = monaco.editor.createDiffEditor(host.current, {
      ...OPTIONS,
      readOnly: true,
      originalEditable: false,
      renderSideBySide: false,
      // Two wide grey columns that repeat what the scrollbar shows.
      renderOverviewRuler: false,
      hideUnchangedRegions: { enabled: true },
    });
    editor.setModel({ original, modified });
    return () => {
      editor.dispose();
      original.dispose();
      modified.dispose();
    };
  }, [path, before, after]);
  useEffect(() => monaco.editor.setTheme(dark ? "studio-dark" : "studio-light"), [dark]);
  return <div ref={host} className={cn("h-full min-h-0 w-full", className)} />;
}
