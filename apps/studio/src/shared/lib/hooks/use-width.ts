import { useEffect, useRef, useState } from "react";

/** How wide and how high an element is, for what is drawn to fill it. 0 before it is on the page. */
export function useSize<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [{ width, height }, setSize] = useState({ width: 0, height: 0 });
  useEffect(() => {
    if (!ref.current) return;
    const observer = new ResizeObserver(([entry]) => {
      const size = {
        width: Math.floor(entry?.contentRect.width ?? 0),
        height: Math.floor(entry?.contentRect.height ?? 0),
      };
      setSize((before) => (before.width === size.width && before.height === size.height ? before : size));
    });
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, []);
  return [ref, width, height] as const;
}

/** Only how wide an element is. */
export function useWidth<T extends HTMLElement>() {
  const [ref, width] = useSize<T>();
  return [ref, width] as const;
}
