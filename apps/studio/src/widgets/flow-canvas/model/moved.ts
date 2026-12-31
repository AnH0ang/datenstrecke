import { useRef, useState } from "react";

import type { LayoutGraph, Positions } from "@/shared/lib/layout";

const NONE: Positions = {};

function stored(key: string | undefined): Positions {
  if (!key) return NONE;
  try {
    return (JSON.parse(localStorage.getItem(key) ?? "null") as Positions | null) ?? NONE;
  } catch {
    return NONE;
  }
}

/**
 * Where cards were dragged to, laid over the computed positions. It is view state of this browser,
 * so no coordinate reaches a file or the server. Tidying up forgets it.
 */
export function useMoved(key: string | undefined) {
  const [state, setState] = useState(() => ({ key, positions: stored(key) }));
  // Another graph has its own positions.
  const now = state.key === key ? state : { key, positions: stored(key) };
  if (now !== state) setState(now);
  // Several changes can arrive between two renders.
  const live = useRef(now.positions);
  live.current = now.positions;
  const write = (positions: Positions, keep: boolean) => {
    live.current = positions;
    setState({ key, positions });
    if (!keep || !key) return;
    if (Object.keys(positions).length) localStorage.setItem(key, JSON.stringify(positions));
    else localStorage.removeItem(key);
  };
  return {
    moved: now.positions,
    /** The positions as of the last change, which a render may not have seen yet. */
    latest: () => live.current,
    /** `keep` writes them to the browser, which a drag does once, when it ends. */
    move: (next: Positions, keep: boolean) => write({ ...live.current, ...next }, keep),
    clear: () => write(NONE, true),
  };
}

/**
 * A new node is laid out next to its last input. If that input was moved by hand, the new node comes along,
 * so that it appears where the eye is and not where the input used to be.
 */
export function follow(graph: LayoutGraph, before: Positions, after: Positions, moved: Positions): Positions {
  const axis = graph.direction === "RIGHT" ? "x" : "y";
  const next: Positions = {};
  for (const { id } of graph.nodes) {
    const own = after[id];
    if (!own || before[id] || moved[id]) continue;
    let last: string | undefined;
    for (const { source, target } of graph.edges) {
      const at = after[source];
      if (target === id && at && (!last || at[axis] > after[last]![axis])) last = source;
    }
    const [from, to] = last ? [after[last], moved[last]] : [];
    if (from && to) next[id] = { x: own.x + to.x - from.x, y: own.y + to.y - from.y };
  }
  return next;
}
