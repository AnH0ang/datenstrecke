import { create } from "zustand";
import { persist } from "zustand/middleware";

type Guide = {
  /** The project that the guide leads through. Empty while nobody has asked for it. */
  project: string;
  /** The chapters that somebody has seen to the end. */
  done: string[];
  /** Where a tour is. It ends with the page, and only what is done is kept in the browser. */
  tour: { chapter: string; step: number } | null;
};

export const useGuide = create<Guide>()(
  persist((): Guide => ({ project: "", done: [], tour: null }), {
    name: "guide",
    partialize: ({ project, done }) => ({ project, done }),
  }),
);

/** Offers the guide in a project. What was done in another one counts as well, because it is the same Studio. */
export const guideOffer = (project: string) => useGuide.setState({ project, tour: null });
export const guideHide = () => useGuide.setState({ project: "", tour: null });
export const tourStart = (chapter: string) => useGuide.setState({ tour: { chapter, step: 0 } });
export const tourMove = (step: number) => useGuide.setState(({ tour }) => ({ tour: tour && { ...tour, step } }));
export const tourEnd = () => useGuide.setState({ tour: null });
export const chapterDone = (chapter: string) =>
  useGuide.setState(({ done }) => (done.includes(chapter) ? {} : { done: [...done, chapter] }));
