import { cn } from "cn";
import { useEffect, useRef } from "react";

import { HOST, typeOf, useEditorTheme } from "../model/look";
import { languageOf, monaco, OPTIONS } from "../model/monaco";

type Props = { path: string; before: string; after: string; className?: string };

export default function DiffView({ path, before, after, className }: Props) {
  const host = useRef<HTMLDivElement>(null);
  useEditorTheme(host);
  useEffect(() => {
    if (!host.current) return;
    const language = languageOf(path);
    const [original, modified] = [
      monaco.editor.createModel(before, language),
      monaco.editor.createModel(after, language),
    ];
    const place = document.createElement("div");
    place.className = "size-full";
    host.current.append(place);
    const editor = monaco.editor.createDiffEditor(place, {
      ...OPTIONS,
      ...typeOf(host.current),
      readOnly: true,
      originalEditable: false,
      renderSideBySide: false,
      // Two wide grey columns that repeat what the scrollbar shows.
      renderOverviewRuler: false,
      hideUnchangedRegions: { enabled: true },
    });
    editor.setModel({ original, modified });
    const end = () => {
      editor.dispose();
      original.dispose();
      modified.dispose();
    };
    return () => {
      place.remove();
      // As long as a worker still compares the texts, Monaco needs them, or it throws an error that nobody can catch.
      if (editor.getLineChanges()) end();
      else editor.onDidUpdateDiff(end);
    };
  }, [path, before, after]);
  return <div ref={host} className={cn(HOST, className)} />;
}
