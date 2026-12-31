import { type RefObject, useLayoutEffect, useRef } from "react";

import { type Box, placeBeside, placeCorner, placeInside, type Point } from "./place";

/** How long a page may take until the card goes to the corner without what it points at. */
const PATIENCE = 1_000;
/** How long the card takes from one place to the next one. */
const GLIDE = 250;

const viewOf = () => ({ width: window.innerWidth, height: window.innerHeight });

/** What a step points at. A page that is still empty has a box in its place, which says so. */
function elementsOf(target: string) {
  const named = document.querySelectorAll(`[data-guide="${target}"]`);
  return [...(named.length ? named : document.querySelectorAll('main [data-slot="empty"]'))];
}

/** What the window shows of an element. */
function boxOf(element: Element): Box | undefined {
  const { left, top, right, bottom } = element.getBoundingClientRect();
  const view = viewOf();
  const from = { left: Math.max(left, 0), top: Math.max(top, 0) };
  const width = Math.min(right, view.width) - from.left;
  const height = Math.min(bottom, view.height) - from.top;
  return width > 0 && height > 0 ? { ...from, width, height } : undefined;
}

type Where = {
  /** The `data-guide` of what the card points at. */
  target: string;
  /** Whether the page that has it is open. */
  here: boolean;
  /** Whether somebody has gone to another page. */
  away: boolean;
};

/** Where the card is, what it stands beside, and how far away the place before was. */
type Last = { at: Point; beside: Element | undefined; shift: Point; since: number };
const NONE: Point = { left: 0, top: 0 };

/**
 * Keeps a card beside what it points at, also while the page scrolls, loads or changes its size. Until the page has
 * that, the card stays where it is, so that nobody has to look for it. Without it, the card goes to the corner.
 */
export function usePlace(ref: RefObject<HTMLElement | null>, { target, here, away }: Where) {
  const last = useRef<Last>(undefined);
  useLayoutEffect(() => {
    const start = performance.now();
    const glide = window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 1 : GLIDE;
    let met = false;
    let frame = 0;
    const put = (card: HTMLElement, next: Last) => {
      last.current = next;
      card.style.translate = `${next.at.left}px ${next.at.top}px`;
      card.dataset["corner"] = String(!next.beside);
    };

    const look = () => {
      frame = requestAnimationFrame(look);
      const card = ref.current;
      if (!card) return;
      const now = performance.now();
      const view = viewOf();
      const size = { width: card.offsetWidth, height: card.offsetHeight };
      const found = here ? elementsOf(target) : [];
      if (found[0] && !met) {
        met = true;
        // What starts further down comes up, which makes room for the card below it.
        if (found[0].getBoundingClientRect().top > view.height / 2) found[0].scrollIntoView();
      }
      const element = found.find(boxOf);
      const before = last.current;
      if (before && !element && !away && now - start < PATIENCE) {
        put(card, { ...before, at: placeInside(before.at, size, view), shift: NONE });
        return;
      }

      const place = element && placeBeside(boxOf(element) as Box, size, view);
      const goal = place ?? placeCorner(size, view);
      const beside = place && element;
      // It glides to another place, but it follows a page that scrolls at once.
      const moves = before && before.beside !== beside;
      const shift = moves
        ? { left: before.at.left - goal.left, top: before.at.top - goal.top }
        : (before?.shift ?? NONE);
      const since = moves ? now : (before?.since ?? now);
      const rest = Math.max(0, 1 - (now - since) / glide) ** 3;
      put(card, {
        at: { left: goal.left + shift.left * rest, top: goal.top + shift.top * rest },
        beside,
        shift,
        since,
      });
    };
    look();
    return () => cancelAnimationFrame(frame);
  }, [ref, target, here, away]);
}
