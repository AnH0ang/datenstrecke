import { render } from "pele";

/** Draws a diagram at build time, so that a reader loads no diagram library. Phones get a layout of their own. */
export function Mermaid({ chart }: { chart: string }) {
  const wide = render(chart, { idPrefix: "wide" }).svg;
  const narrow = render(chart, { idPrefix: "narrow", maxWidth: 340 }).svg;
  return (
    <div className="@container my-6">
      <div className="@max-xl:hidden" dangerouslySetInnerHTML={{ __html: wide }} />
      <div className="@xl:hidden" dangerouslySetInnerHTML={{ __html: narrow }} />
    </div>
  );
}
