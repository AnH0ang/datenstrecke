import { useQuery } from "@tanstack/react-query";

import { isActive } from "@/entities/run";
import { useInstanceAllowed } from "@/entities/session";
import { projectListOptions } from "@/shared/api";

import { CHAPTERS } from "./chapters";
import { useGuide } from "./store";

/** How far somebody is. Undefined when no guide is wanted, or when its project is gone. */
export function useProgress() {
  const { project, done } = useGuide();
  const allowed = useInstanceAllowed();
  const { data } = useQuery({
    ...projectListOptions(),
    enabled: project !== "",
    // The guide says when the first build has ended.
    refetchInterval: ({ state }) => {
      const run = state.data?.projects.find(({ slug }) => slug === project)?.health.last_run;
      return run && isActive(run.status) ? 3000 : false;
    },
  });
  const found = data?.projects.find(({ slug }) => slug === project);
  if (!found) return undefined;
  const run = found.health.last_run;
  /** The last item is no chapter: it is done as soon as there is a project that is not the demo. */
  const own = allowed("project:create") ? undefined : { done: data?.projects.some(({ demo }) => !demo) ?? false };
  const seen = CHAPTERS.filter(({ id }) => done.includes(id)).length + (own?.done ? 1 : 0);
  return {
    project,
    done,
    own,
    /** The build that is going on. */
    building: run && isActive(run.status) ? run.id : undefined,
    seen,
    total: CHAPTERS.length + (own ? 1 : 0),
  };
}

export type Progress = NonNullable<ReturnType<typeof useProgress>>;
