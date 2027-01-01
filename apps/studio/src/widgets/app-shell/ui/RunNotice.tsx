import { t } from "@lingui/core/macro";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { useEffect, useRef } from "react";
import { toast } from "sonner";

import { runTargets } from "@/entities/run";
import { nodeListQueryKey, runOwnListOptions, type RunOwnListOutputRuns as OwnRun } from "@/shared/api";
import { duration } from "@/shared/lib/format";

import { lookAgain, runsEnded, runTold } from "../model/ended";

/** Says on every page that a run has ended which the person has started. It asks the server only while one is going on. */
export function RunNotice() {
  const client = useQueryClient();
  const navigate = useNavigate();
  const { data } = useQuery({
    ...runOwnListOptions(),
    refetchInterval: ({ state }) => lookAgain(state.data?.runs ?? [], Date.now()),
    // The desktop app tells it while its window is hidden, too.
    refetchIntervalInBackground: Boolean(window.desktop),
  });
  const tell = (run: OwnRun) => {
    const { id, project, environment: env, status } = run;
    // The page that is open may show what the run has changed.
    const about = { path: { project }, query: { env } };
    for (const queryKey of [nodeListQueryKey(about), [{ _id: "nodeGet", ...about }], ["check", project, env]])
      void client.invalidateQueries({ queryKey });
    if (runTold(id)) return;
    const message = {
      id,
      description: [project, env, runTargets(run), run.duration === null ? "" : duration(run.duration)]
        .filter(Boolean)
        .join(" · "),
      action: {
        label: t`Open run`,
        onClick: () =>
          void navigate({ to: "/projects/$project/runs/$run", params: { project, run: id }, search: { env } }),
      },
    };
    const title =
      status === "failed"
        ? t`The build failed`
        : status === "cancelled"
          ? t`The build was cancelled`
          : t`The build succeeded`;
    if (status === "failed") toast.error(title, message);
    else if (status === "cancelled") toast.info(title, message);
    else toast.success(title, { ...message, duration: 10_000 });
    // Somebody who looks at another window does not see the message on the page.
    if (!document.hasFocus())
      window.desktop?.notify({
        title,
        body: message.description,
        to: `/projects/${project}/runs/${id}?${new URLSearchParams({ env }).toString()}`,
      });
  };
  const before = useRef<OwnRun[]>(undefined);
  useEffect(() => {
    if (!data) return;
    runsEnded(before.current, data.runs).forEach(tell);
    before.current = data.runs;
    // Only another answer has something new to tell.
    // oxlint-disable-next-line react/exhaustive-deps
  }, [data]);
  return null;
}
