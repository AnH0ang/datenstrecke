import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo } from "react";

import { useEnvironment } from "@/entities/environment";
import { changedFiles, useFlowDocument } from "@/entities/flow";
import { isActive } from "@/entities/run";
import { changeGetOptions, flowFileListOptions, nodeListOptions, runGetOptions, runListOptions } from "@/shared/api";

/** Opens the branch's files in the editor. Unsaved edits of the same branch survive a visit to another page. */
export function useOpenDocument() {
  const { project, branch, path } = useEnvironment();
  const key = `${project}@${branch}`;
  const found = useQuery({ ...flowFileListOptions({ path, query: { ref: branch } }), staleTime: 0 });
  const open = useFlowDocument((state) => state.open);
  const current = useFlowDocument((state) => state.key);
  useEffect(() => {
    if (!found.data) return;
    const state = useFlowDocument.getState();
    const dirty = changedFiles(state.base, state.files).length > 0;
    if (state.key === key && (dirty || state.commit === found.data.commit)) return;
    open(key, found.data.commit, found.data.files);
  }, [found.data, key, open]);
  useEffect(() => {
    const warn = (event: BeforeUnloadEvent) => {
      const { base, files } = useFlowDocument.getState();
      if (changedFiles(base, files).length) event.preventDefault();
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, []);
  return { ready: current === key, error: found.error, retry: () => void found.refetch() };
}

export function useNodeStates() {
  const { path, query, allowed } = useEnvironment();
  const { data } = useQuery({ ...nodeListOptions({ path, query }), enabled: !allowed("dataset:read") });
  return useMemo(() => Object.fromEntries((data?.nodes ?? []).map((node) => [node.node, node])), [data]);
}

/** The run that is going on in this environment. When it ends, what it changed is read again. */
export function useLiveRun() {
  const { path, query, allowed } = useEnvironment();
  const client = useQueryClient();
  const enabled = !allowed("run:read");
  const list = useQuery({
    ...runListOptions({ path, query }),
    enabled,
    refetchInterval: ({ state }) => (state.data?.results.some((run) => isActive(run.status)) ? 2000 : 15_000),
  });
  const newest = list.data?.results[0];
  const active = list.data?.results.find((run) => isActive(run.status));
  const detail = useQuery({
    ...runGetOptions({ path: { ...path, run: active?.id ?? "" }, query }),
    enabled: enabled && active !== undefined,
    refetchInterval: 2000,
  });
  const activeId = active?.id;
  useEffect(() => {
    if (!activeId) return;
    return () => {
      void client.invalidateQueries({ queryKey: nodeListOptions({ path, query }).queryKey });
      void client.invalidateQueries({ queryKey: ["check", path.project, query.env] });
      void client.invalidateQueries({ queryKey: ["preview", path.project, query.env] });
    };
    // Only the end of a run matters here.
    // oxlint-disable-next-line react/exhaustive-deps
  }, [activeId]);
  return { newest, run: active ? detail.data : undefined };
}

/** Nodes that the branch changes against `main`, for the colour mode. */
export function useBranchChanges(enabled: boolean): Record<string, string> {
  const { path, branch, isMain } = useEnvironment();
  const { data } = useQuery({ ...changeGetOptions({ path, query: { branch } }), enabled: enabled && !isMain });
  return useMemo(() => Object.fromEntries((data?.nodes ?? []).map((node) => [node.node, node.status])), [data]);
}
