import { useQuery } from "@tanstack/react-query";
import { useMemo, useRef } from "react";

import { useEnvironment } from "@/entities/environment/@x/flow";
import { flowFileListOptions, stepListOptions } from "@/shared/api";

import { useSettledOverrides } from "./check";
import { type FlowGraph, type Files, graphDerive, TRANSFORM_TYPES } from "./graph";
import { flowSchemaOptions, type Plugin, pluginsKnown, pluginsLearn, pluginsRead } from "./plugins";
import type { Functions } from "./ports";
import { useFlowDocument } from "./store";

const NONE: Functions = {};

/** The Python functions of the branch, which say what a python transform takes and gives. */
export function useFunctions(): Functions {
  const { path, branch, allowed } = useEnvironment();
  const { data } = useQuery({ ...stepListOptions({ path, query: { ref: branch } }), enabled: !allowed("flow:read") });
  return useMemo(
    () =>
      data
        ? Object.fromEntries(
            data.steps
              .filter((step) => !step.trains)
              .map((step) => [step.function, { inputs: step.inputs, ports: step.ports }]),
          )
        : NONE,
    [data],
  );
}

/** The transform types that a package on the server adds, as soon as the schema is there. */
export function usePlugins(): Plugin[] {
  const { data } = useQuery(flowSchemaOptions);
  return useMemo(() => (data ? pluginsLearn(pluginsRead(data.$defs ?? {}, TRANSFORM_TYPES)) : pluginsKnown()), [data]);
}

/** The graph of the open files. A file with a syntax error keeps the shape that it last had. */
export function useFlowGraph(): FlowGraph {
  const files = useFlowDocument((state) => state.files);
  const key = useFlowDocument((state) => state.key);
  const functions = useFunctions();
  const plugins = usePlugins();
  const valid = useRef<{ key: string; files: Files }>({ key, files: {} });
  return useMemo(() => {
    const before = valid.current.key === key ? valid.current.files : {};
    const graph = graphDerive(files, before, functions);
    valid.current = {
      key,
      files: { ...files, ...Object.fromEntries(Object.keys(graph.broken).map((file) => [file, before[file] ?? ""])) },
    };
    return graph;
    // The ports of plugins are known only once their schema is there.
    // oxlint-disable-next-line react/exhaustive-deps
  }, [files, key, functions, plugins]);
}

/** The graph of the branch as the check sees it: the saved files, with the unsaved text in their place. */
export function useBranchGraph(): FlowGraph | undefined {
  const { path, branch, allowed } = useEnvironment();
  const overrides = useSettledOverrides();
  const functions = useFunctions();
  const plugins = usePlugins();
  const options = flowFileListOptions({ path, query: { ref: branch } });
  const { data } = useQuery({ ...options, enabled: !allowed("flow:read") });
  return useMemo(() => {
    if (!data) return undefined;
    const saved = Object.fromEntries(data.files.map((file) => [file.path, file.content]));
    return graphDerive({ ...saved, ...overrides }, saved, functions);
    // oxlint-disable-next-line react/exhaustive-deps
  }, [data, overrides, functions, plugins]);
}
