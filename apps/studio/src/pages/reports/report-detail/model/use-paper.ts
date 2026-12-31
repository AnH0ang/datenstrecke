import { useEffect, useState } from "react";

/** How long the charts take to be drawn again in another width. */
const SETTLE = 400;

/**
 * Prints the page. A chart is drawn for its width on the screen, so the page takes the width of a sheet first, and the
 * charts are drawn for that. The menu of the browser prints at once, which only scales them.
 */
export function usePaper() {
  const [paper, setPaper] = useState(false);
  useEffect(() => {
    const root = document.documentElement;
    let dark = false;
    // Paper is white, so a report is printed in the light colors.
    const start = () => {
      dark = root.classList.contains("dark");
      root.classList.remove("dark");
    };
    const end = () => {
      root.classList.toggle("dark", dark);
      setPaper(false);
    };
    window.addEventListener("beforeprint", start);
    window.addEventListener("afterprint", end);
    return () => {
      window.removeEventListener("beforeprint", start);
      window.removeEventListener("afterprint", end);
    };
  }, []);
  useEffect(() => {
    if (!paper) return;
    const timer = setTimeout(() => window.print(), SETTLE);
    return () => clearTimeout(timer);
  }, [paper]);
  return { paper, print: () => setPaper(true) };
}
