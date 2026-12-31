import { useTheme } from "fumadocs-ui/provider/base";
import { useEffect, useId, useRef } from "react";

/** A code block with the language `mermaid`. It is drawn in the browser, because the library measures the text there. */
export function Diagram({ chart }: { chart: string }) {
  const place = useRef<HTMLDivElement>(null);
  const id = useId().replace(/\W/g, "");
  const { resolvedTheme } = useTheme();

  useEffect(() => {
    let gone = false;
    async function draw() {
      const [{ default: mermaid }] = await Promise.all([import("mermaid"), document.fonts.ready]);
      if (gone || !place.current) return;
      const { fontFamily } = getComputedStyle(place.current);
      mermaid.initialize({ startOnLoad: false, fontFamily, theme: resolvedTheme === "dark" ? "dark" : "neutral" });
      const { svg } = await mermaid.render(`diagram${id}`, chart, place.current);
      if (!gone && place.current) place.current.innerHTML = svg;
    }
    void draw();
    return () => {
      gone = true;
    };
  }, [chart, id, resolvedTheme]);

  return <div ref={place} className="not-prose my-6 overflow-x-auto leading-normal [&_svg]:mx-auto" />;
}
