import { useEffect, useState } from "react";

export type Box = { left: number; top: number; width: number; height: number };

/** How long a page may take until a step shows without the element that it points at. */
const PATIENCE = 8_000;
const EDGE = 6;

/** The first visible element with a name, as far as the window shows it. */
function boxOf(name: string): Box | null {
  for (const element of document.querySelectorAll(`[data-guide="${name}"]`)) {
    const { left, top, right, bottom } = element.getBoundingClientRect();
    const box = { left: Math.max(left - EDGE, 0), top: Math.max(top - EDGE, 0) };
    const width = Math.min(right + EDGE, window.innerWidth) - box.left;
    const height = Math.min(bottom + EDGE, window.innerHeight) - box.top;
    if (right > left && width > EDGE && height > EDGE) return { ...box, width, height };
  }
  return null;
}

const same = (a: Box | null | undefined, b: Box | null) =>
  a === b || (a && b && (["left", "top", "width", "height"] as const).every((key) => Math.abs(a[key] - b[key]) < 1));

/**
 * Where the element of a step is, also after the page has scrolled, loaded or changed its size. Undefined while the
 * page is on its way, and null when it has no such element.
 */
export function useTarget(name: string, ready: boolean): Box | null | undefined {
  const [box, setBox] = useState<Box | null>();
  useEffect(() => {
    setBox(undefined);
    if (!ready) return;
    const end = performance.now() + PATIENCE;
    let shown = false;
    let frame = 0;
    const look = () => {
      const found = boxOf(name);
      if (found && !shown) {
        shown = true;
        // Its place is read again by the next frame.
        document.querySelector(`[data-guide="${name}"]`)?.scrollIntoView({ block: "nearest" });
      } else if (found || shown || performance.now() > end) {
        setBox((before) => (same(before, found) ? before : found));
      }
      frame = requestAnimationFrame(look);
    };
    look();
    return () => cancelAnimationFrame(frame);
  }, [name, ready]);
  return box;
}
