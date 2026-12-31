import { type RefObject, useEffect, useRef } from "react";

/** How near the edge the pointer has to be, and how far one step goes, in pixels. */
const [EDGE, STEP] = [56, 10];

const scrollerOf = (element: HTMLElement | null): HTMLElement | null =>
  !element || /auto|scroll/.test(getComputedStyle(element).overflowY) ? element : scrollerOf(element.parentElement);

/** Scrolls the page while something is dragged at its upper or lower edge. The library of the grid does not. */
export function useEdgeScroll(holder: RefObject<HTMLElement | null>) {
  const stop = useRef<(() => void) | null>(null);
  useEffect(() => () => stop.current?.(), []);
  return {
    start: () => {
      const scroller = scrollerOf(holder.current);
      if (!scroller) return;
      let last: MouseEvent | null = null;
      let frame = 0;
      const follow = (event: MouseEvent) => {
        last = event;
      };
      const step = () => {
        frame = requestAnimationFrame(step);
        if (!last) return;
        const { top, bottom } = scroller.getBoundingClientRect();
        // What is dragged makes the page as long as it likes, so the page ends where its tiles do.
        const more = (holder.current?.getBoundingClientRect().bottom ?? 0) > bottom - EDGE;
        const by = last.clientY < top + EDGE ? -STEP : last.clientY > bottom - EDGE && more ? STEP : 0;
        const before = scroller.scrollTop;
        if (by) scroller.scrollBy(0, by);
        // What is dragged only follows the pointer, which stands still while the page moves below it.
        if (scroller.scrollTop !== before)
          document.dispatchEvent(
            new MouseEvent("mousemove", { clientX: last.clientX, clientY: last.clientY, bubbles: true }),
          );
      };
      window.addEventListener("mousemove", follow);
      frame = requestAnimationFrame(step);
      stop.current = () => {
        cancelAnimationFrame(frame);
        window.removeEventListener("mousemove", follow);
      };
    },
    stop: () => stop.current?.(),
  };
}
