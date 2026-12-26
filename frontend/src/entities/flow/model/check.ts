import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";

import { useEnvironment } from "@/entities/environment/@x/flow";
import { checkRun, type CheckRunOutput } from "@/shared/api";

import { overridesOf, useFlowDocument } from "./store";

const PAUSE = 600;

function useSettled<T>(value: T, delay: number): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), delay);
    return () => clearTimeout(timer);
  }, [value, delay]);
  return settled;
}

/** The unsaved text of this branch, or nothing when the open document belongs to another one. */
export function useOverrides(): Record<string, string> {
  const { project, branch } = useEnvironment();
  const { key, base, files } = useFlowDocument();
  return useMemo(
    () => (key === `${project}@${branch}` ? overridesOf(base, files) : {}),
    [key, project, branch, base, files],
  );
}

/** Diagnostics, schemas and the state of every node, for the files as they are being edited. */
export function useCheck(enabled = true) {
  const { path, query, allowed } = useEnvironment();
  const overrides = useSettled(useOverrides(), PAUSE);
  return useQuery<CheckRunOutput>({
    queryKey: ["check", path.project, query.env, overrides],
    queryFn: async ({ signal }) =>
      (await checkRun({ path, query, body: { overrides }, signal, throwOnError: true })).data,
    placeholderData: (previous, before) =>
      before?.queryKey[1] === path.project && before.queryKey[2] === query.env ? keepPreviousData(previous) : undefined,
    enabled: enabled && !allowed("dataset:read"),
    staleTime: 30_000,
    retry: false,
  });
}
