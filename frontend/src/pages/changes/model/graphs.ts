import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";

import { useEnvironment } from "@/entities/environment";
import {
  checkOptions,
  columnsLost,
  type FlowGraph,
  graphDerive,
  type Impact,
  useCheck,
  useFunctions,
  usePlugins,
} from "@/entities/flow";
import { useAllowed } from "@/entities/session";
import { type ChangeGetOutput, flowFileListOptions } from "@/shared/api";

import { type ReportUse, reportsUsing, useReportFiles } from "./reports";

/** What the flows are on the branch, and what they are on `main`. */
export function useGraphs(change: ChangeGetOutput): { after: FlowGraph; before: FlowGraph } | null {
  const { path, branch } = useEnvironment();
  const functions = useFunctions();
  const plugins = usePlugins();
  const { data } = useQuery(flowFileListOptions({ path, query: { ref: branch } }));
  return useMemo(() => {
    if (!data) return null;
    const now = Object.fromEntries(data.files.map((file) => [file.path, file.content]));
    // What main holds: the files of the branch, with the changed ones as they were.
    const old = { ...now };
    for (const file of change.files) {
      if (file.before === null) delete old[file.path];
      else old[file.path] = file.before;
    }
    return { after: graphDerive(now, {}, functions), before: graphDerive(old, {}, functions) };
    // The ports of plugins are known only once their schema is there.
    // oxlint-disable-next-line react/exhaustive-deps
  }, [data, change.files, functions, plugins]);
}

/** The columns that the branch takes away from `prod`, once both checks have run. */
export function useImpact(change: ChangeGetOutput): {
  impact: Impact | null;
  /** For each of the losses, the reports that show something of it. */
  reports: ReportUse[][];
  blocked: string | undefined;
  error: unknown;
} {
  const { path, project } = useEnvironment();
  const blocked = useAllowed(project, "prod")("dataset:read");
  const graphs = useGraphs(change);
  const check = useCheck();
  const prod = useQuery({ ...checkOptions({ path, query: { env: "prod" } }, {}), enabled: !blocked });
  const impact = useMemo(
    () =>
      graphs && check.data && prod.data
        ? columnsLost({ graph: graphs.before, known: prod.data }, { graph: graphs.after, known: check.data })
        : null,
    [graphs, check.data, prod.data],
  );
  const files = useReportFiles(change, Boolean(impact?.losses.length));
  const reports = useMemo(
    () => (impact?.losses ?? []).map((loss) => reportsUsing(loss, files.before, files.after)),
    [impact, files],
  );
  return { impact, reports, blocked, error: prod.error ?? check.error };
}
