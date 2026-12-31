import { create } from "zustand";
import { persist } from "zustand/middleware";

import type { Stop } from "./chapters";

type Tour = { chapter: string; step: number };

type Guide = {
  /** The project that the guide leads through. Empty while nobody has asked for it. */
  project: string;
  /** The chapters that somebody has seen to the end. */
  done: string[];
  /** The step that shows. It stays while somebody looks around in the project, also after a reload. */
  tour: Tour | null;
};

export const useGuide = create<Guide>()(
  persist((): Guide => ({ project: "", done: [], tour: null }), { name: "guide" }),
);

/** Offers the guide in a project. What was done in another one counts as well, because it is the same Studio. */
export const guideOffer = (project: string) => useGuide.setState({ project, tour: null });
export const guideHide = () => useGuide.setState({ project: "", tour: null });
export const tourEnd = () => useGuide.setState({ tour: null });

/** Shows a step. Whoever sees the last one of a chapter is done with it. */
export function tourShow(project: string, { chapter, at }: Stop): Tour {
  const tour = { chapter: chapter.id, step: at };
  const last = at === chapter.steps.length - 1;
  useGuide.setState(({ done }) => ({
    project,
    tour,
    done: last && !done.includes(chapter.id) ? [...done, chapter.id] : done,
  }));
  return tour;
}
