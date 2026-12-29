import { useQuery } from "@tanstack/react-query";
import { useMemo, useRef } from "react";

import { useEnvironment } from "@/entities/environment/@x/flow";
import { stepListOptions } from "@/shared/api";

import { type FlowGraph, type Files, graphDerive } from "./graph";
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

/** The graph of the open files. A file with a syntax error keeps the shape that it last had. */
export function useFlowGraph(): FlowGraph {
  const files = useFlowDocument((state) => state.files);
  const key = useFlowDocument((state) => state.key);
  const functions = useFunctions();
  const valid = useRef<{ key: string; files: Files }>({ key, files: {} });
  return useMemo(() => {
    const before = valid.current.key === key ? valid.current.files : {};
    const graph = graphDerive(files, before, functions);
    valid.current = {
      key,
      files: { ...files, ...Object.fromEntries(Object.keys(graph.broken).map((file) => [file, before[file] ?? ""])) },
    };
    return graph;
  }, [files, key, functions]);
}
