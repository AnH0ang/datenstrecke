import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef } from "react";

import { builtOf, subjectsOf } from "./parts";
import { nodesOf, reportsOf } from "./use-guide-show";

/** What the guide shows in a project, and what of it is built. Undefined until the project has answered. */
export function useParts(project: string, building: boolean) {
  const client = useQueryClient();
  const nodes = useQuery({ ...nodesOf(project), refetchInterval: building ? 3000 : false }).data?.nodes;
  const reports = useQuery(reportsOf(project)).data?.reports;
  const parts = useMemo(
    () => (nodes && reports ? { subjects: subjectsOf(nodes, reports), built: builtOf(nodes, building) } : undefined),
    [nodes, reports, building],
  );

  // The page that is open was empty until now.
  const state = parts && JSON.stringify(parts.built);
  const before = useRef(state);
  useEffect(() => {
    if (before.current && before.current !== state) void client.invalidateQueries();
    before.current = state;
  }, [client, state]);
  return parts;
}
