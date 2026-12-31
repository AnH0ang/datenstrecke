/**
 * What the browser paints, as `#rrggbb`: for the editor and for files, which know no other way to write a colour. Each
 * colour lies over the ones before it, which counts for one that can be seen through.
 */
export function hexOf(...colors: string[]): string {
  const context = new OffscreenCanvas(1, 1).getContext("2d");
  if (!context) return "#808080";
  for (const color of colors) {
    context.fillStyle = color;
    context.fillRect(0, 0, 1, 1);
  }
  const bytes = context.getImageData(0, 0, 1, 1).data.slice(0, 3);
  return `#${Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("")}`;
}

/** The colours of the page behind names such as `--card`. */
export function colorsOf(names: string[]): Record<string, string> {
  // A variable is only a text. The browser works out its colour once an element has it.
  const probe = document.body.appendChild(document.createElement("span"));
  const found = names.map((name) => {
    probe.style.color = `var(${name})`;
    return [name, hexOf(getComputedStyle(probe).color)];
  });
  probe.remove();
  return Object.fromEntries(found) as Record<string, string>;
}
