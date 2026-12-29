import { type FlowGraph, reach } from "@/entities/flow";
import type { Side } from "@/widgets/flow-canvas";

/** One hidden part of the graph, as it is kept in the browser: everything before or after a node. */
export type Fold = `${Side}:${string}`;
export const foldOf = (name: string, side: Side): Fold => `${side}:${name}`;

const parts = (fold: Fold): [Side, string] => {
  const at = fold.indexOf(":");
  return [fold.slice(0, at) as Side, fold.slice(at + 1)];
};
const behind = (graph: FlowGraph, fold: Fold) => {
  const [side, name] = parts(fold);
  return reach(graph, name, side === "before" ? "upstream" : "downstream");
};

export type Folded = { hidden: Set<string>; counts: Record<string, { before: number; after: number }> };

/** What the folds hide, and how much of it each node says is hidden. A flow counts only what its page would show. */
export function foldsRead(graph: FlowGraph, folds: Fold[], flow: string): Folded {
  const within = new Set(graph.nodes.filter((node) => !flow || node.file === flow).map((node) => node.name));
  // A node of another flow is on the page as well when a wire leads to it.
  const shown = new Set(within);
  for (const edge of graph.edges)
    if (within.has(edge.source) || within.has(edge.target)) shown.add(edge.source).add(edge.target);
  const found: Folded = { hidden: new Set(), counts: {} };
  for (const fold of folds) {
    const [side, name] = parts(fold);
    if (!graph.byName[name]) continue;
    const gone = [...behind(graph, fold)];
    gone.forEach((item) => found.hidden.add(item));
    const count = (found.counts[name] ??= { before: 0, after: 0 });
    count[side] = gone.filter((item) => shown.has(item)).length;
  }
  return found;
}

/** The folds that are left when a node has to be seen. */
export const foldsReveal = (graph: FlowGraph, folds: Fold[], name: string): Fold[] =>
  folds.filter((fold) => !behind(graph, fold).has(name));
