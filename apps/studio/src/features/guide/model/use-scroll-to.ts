import { useEffect } from "react";

/** How long a page may take to load what a step points at. */
const PATIENCE = 10_000;

/** Brings what a step points at into view as soon as the page has it, if it starts further down. */
export function useScrollTo(target: string, here: boolean) {
  useEffect(() => {
    if (!here) return;
    const end = performance.now() + PATIENCE;
    const look = setInterval(() => {
      const found = document.querySelector(`[data-guide="${target}"]`);
      if (found || performance.now() > end) clearInterval(look);
      if (found && found.getBoundingClientRect().top > window.innerHeight / 2) found.scrollIntoView();
    }, 100);
    return () => clearInterval(look);
  }, [target, here]);
}
