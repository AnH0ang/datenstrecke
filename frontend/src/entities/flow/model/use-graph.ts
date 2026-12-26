import { useMemo, useRef } from "react";

import { type FlowGraph, type Files, graphDerive } from "./graph";
import { useFlowDocument } from "./store";

/** The graph of the open files. A file with a syntax error keeps the shape that it last had. */
export function useFlowGraph(): FlowGraph {
  const files = useFlowDocument((state) => state.files);
  const key = useFlowDocument((state) => state.key);
  const valid = useRef<{ key: string; files: Files }>({ key, files: {} });
  return useMemo(() => {
    const before = valid.current.key === key ? valid.current.files : {};
    const graph = graphDerive(files, before);
    valid.current = {
      key,
      files: { ...files, ...Object.fromEntries(Object.keys(graph.broken).map((file) => [file, before[file] ?? ""])) },
    };
    return graph;
  }, [files, key]);
}
