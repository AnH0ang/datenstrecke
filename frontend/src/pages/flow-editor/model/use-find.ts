import { useQueries, useQuery } from "@tanstack/react-query";
import { useMemo } from "react";

import { useEnvironment } from "@/entities/environment";
import type { FlowGraph } from "@/entities/flow";
import { fileGetOptions, stepListOptions } from "@/shared/api";
import { textOf } from "@/shared/lib/text";

import type { Known } from "./cards";
import { type Filter, FILTERS, type Found, functionText, nodesFind, type Wanted } from "./find";

/** The source text of the functions that the transforms run. It is only read once somebody searches for a text. */
function useCode(graph: FlowGraph, enabled: boolean): Record<string, string> {
  const { path, branch, allowed } = useEnvironment();
  const query = { ref: branch };
  const steps = useQuery({ ...stepListOptions({ path, query }), enabled: enabled && !allowed("flow:read") });
  const used = new Set(graph.nodes.map((node) => textOf(node.value.function)).filter(Boolean));
  const wanted = (steps.data?.steps ?? []).filter((step) => used.has(step.function));
  const files = [...new Set(wanted.map((step) => step.file))];
  const texts = useQueries({
    queries: files.map((file) => ({ ...fileGetOptions({ path: { ...path, path: file }, query }), enabled })),
  });
  return Object.fromEntries(
    wanted.map((step) => {
      const text = texts[files.indexOf(step.file)]?.data?.content ?? "";
      return [step.function, functionText(text, step.line)];
    }),
  );
}

/** What a search finds, and how many stops each filter would have. */
export function useFind(
  graph: FlowGraph,
  flow: string,
  known: Known,
  wanted: Wanted,
): { found: Found | undefined; counts: Record<Filter, number> } {
  const code = useCode(graph, wanted.text.trim() !== "");
  const { check, states, run } = known;
  const key = JSON.stringify([wanted, code]);
  return useMemo(() => {
    const find = (change: Partial<Wanted>) =>
      nodesFind({ graph, flow, known: { check, states, run }, code, wanted: { ...wanted, ...change } });
    const count = (filter: Filter) => find({ filters: [filter] })?.hits.length ?? 0;
    const counts = Object.fromEntries((Object.keys(FILTERS) as Filter[]).map((filter) => [filter, count(filter)]));
    return { found: find({}), counts: counts as Record<Filter, number> };
    // `key` stands for what is wanted and for the code, which are new objects each time.
    // oxlint-disable-next-line react/exhaustive-deps
  }, [graph, flow, check, states, run, key]);
}
