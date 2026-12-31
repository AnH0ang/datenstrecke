import { type QueryClient, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";

import { nodeListOptions, reportListOptions } from "@/shared/api";

import { type Stop, stopNext } from "./chapters";
import { type Subjects, subjectsOf } from "./parts";
import { tourShow, useGuide } from "./store";

export const nodesOf = (project: string) => nodeListOptions({ path: { project }, query: { env: "prod" } });
export const reportsOf = (project: string) => reportListOptions({ path: { project } });

/** Where a step is in a project. */
export function addressOf({ step }: Stop, project: string, subjects: Subjects) {
  const { page, search } = step.place(subjects);
  // Where the canvas has no room beside it, the settings of a card open over the page, and over the step as well.
  const narrow = window.matchMedia("(max-width: 1023px)").matches && { node: undefined };
  return { to: `/projects/${encodeURIComponent(project)}${page}`, search: { env: "prod", ...search, ...narrow } };
}

async function subjectsRead(client: QueryClient, project: string): Promise<Subjects> {
  try {
    const [{ nodes }, { reports }] = await Promise.all([
      client.ensureQueryData(nodesOf(project)),
      client.ensureQueryData(reportsOf(project)),
    ]);
    return subjectsOf(nodes, reports);
  } catch {
    // The lists are pages as well, and they say what is wrong.
    return {};
  }
}

/**
 * Leads to a step, or to where somebody goes on. The text changes with the click, and the page follows when it can:
 * nobody has to wait for it to read on.
 */
export function useGuideShow() {
  const client = useQueryClient();
  const navigate = useNavigate();
  return async (project: string, stop: Stop = stopNext(useGuide.getState().done)) => {
    const tour = tourShow(project, stop);
    const subjects = await subjectsRead(client, project);
    // Whoever clicks fast is already at another step.
    if (useGuide.getState().tour === tour) await navigate(addressOf(stop, project, subjects) as never);
  };
}
