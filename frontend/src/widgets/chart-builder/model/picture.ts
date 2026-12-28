import { colorsOf, hexOf } from "@/shared/lib/color";

/** What the page gives to a chart by its styles, and a file has to say itself. */
const COLORED = ["fill", "stroke"];
const COPIED = [
  "stroke-width",
  "stroke-dasharray",
  "fill-opacity",
  "stroke-opacity",
  "opacity",
  "font-size",
  "font-weight",
  "text-anchor",
  "paint-order",
];
const FONT = "ui-sans-serif, system-ui, sans-serif";
const NAMESPACE = "http://www.w3.org/2000/svg";
const EDGE = 16;

export type Caption = { title: string; note: string; legend: { name: string; color: string }[] };

function element(name: string, attributes: Record<string, string | number>, text = "") {
  const made = document.createElementNS(NAMESPACE, name);
  for (const [key, value] of Object.entries(attributes)) made.setAttribute(key, String(value));
  made.textContent = text;
  return made;
}

/** A copy of what is drawn on the page, which looks the same without the page. */
function plotCopy(plot: SVGSVGElement): SVGSVGElement {
  const copy = plot.cloneNode(true) as SVGSVGElement;
  const known = new Map<string, string>();
  const hex = (color: string) => {
    if (!known.has(color)) known.set(color, hexOf(color));
    return known.get(color) as string;
  };
  const copies = [copy, ...copy.querySelectorAll("*")];
  [plot, ...plot.querySelectorAll("*")].forEach((original, index) => {
    const target = copies[index];
    const style = getComputedStyle(original);
    if (!target) return;
    for (const name of COLORED) {
      const color = style.getPropertyValue(name);
      target.setAttribute(name, color === "none" || color.startsWith("url") ? color : hex(color));
    }
    for (const name of COPIED) target.setAttribute(name, style.getPropertyValue(name));
    if (original.tagName === "text") target.setAttribute("font-family", FONT);
    target.removeAttribute("class");
    target.removeAttribute("style");
  });
  return copy;
}

/** A chart of the page as an SVG with its title, or null for one that is no drawing. */
export function pictureOf(holder: HTMLElement, { title, note, legend }: Caption): string | null {
  const plot = holder.querySelector<SVGSVGElement>("svg.recharts-surface, svg[data-plot]");
  if (!plot) return null;
  const { width, height } = plot.getBoundingClientRect();
  const paint = colorsOf(["--card", "--card-foreground", "--muted-foreground"]);
  const top = legend.length ? 82 : 60;
  const [whole, tall] = [Math.ceil(width) + 2 * EDGE, Math.ceil(height) + top + EDGE];
  const picture = element("svg", { width: whole, height: tall, viewBox: `0 0 ${whole} ${tall}`, "font-family": FONT });
  const text = { x: EDGE, fill: paint["--card-foreground"] ?? "", "font-weight": 700, "font-size": 15 };
  picture.append(
    element("rect", { width: whole, height: tall, fill: paint["--card"] ?? "" }),
    element("text", { ...text, y: 28 }, title),
    element("text", { x: EDGE, y: 46, fill: paint["--muted-foreground"] ?? "", "font-size": 11 }, note),
  );
  let at = EDGE;
  for (const { name, color } of legend) {
    picture.append(
      element("rect", { x: at, y: 60, width: 10, height: 10, fill: color }),
      element("text", { x: at + 15, y: 69, fill: paint["--card-foreground"] ?? "", "font-size": 11 }, name),
    );
    at += 34 + name.length * 6.5;
  }
  const copy = plotCopy(plot);
  copy.setAttribute("x", String(EDGE));
  copy.setAttribute("y", String(top));
  copy.setAttribute("width", String(width));
  copy.setAttribute("height", String(height));
  picture.append(copy);
  return new XMLSerializer().serializeToString(picture);
}
