import type { ELK, ElkNode } from "elkjs/lib/elk-api";

export type Size = { width: number; height: number };
export type Direction = "RIGHT" | "DOWN";
export type LayoutGraph = {
  nodes: { id: string; size: Size; group?: string | undefined }[];
  edges: { source: string; target: string }[];
  direction: Direction;
};
export type Positions = Record<string, { x: number; y: number }>;

const fresh = {
  "elk.algorithm": "layered",
  "elk.spacing.nodeNode": "24",
  "elk.layered.spacing.nodeNodeBetweenLayers": "64",
};

// Seeded with the positions on screen, every phase keeps what is already placed.
const seeded = {
  ...fresh,
  "elk.layered.cycleBreaking.strategy": "INTERACTIVE",
  "elk.layered.layering.strategy": "INTERACTIVE",
  "elk.layered.crossingMinimization.strategy": "INTERACTIVE",
  "elk.layered.nodePlacement.strategy": "INTERACTIVE",
};

const PADDING = "[top=44,left=16,bottom=16,right=16]";

export type Frame = { x: number; y: number; width: number; height: number };
export type Layout = { positions: Positions; frames: Record<string, Frame> };

/** A function of the files. Coordinates never reach a file or the server. */
export async function layout(elk: ELK, graph: LayoutGraph, previous?: Positions): Promise<Layout> {
  const groups = [...new Set(graph.nodes.flatMap((node) => (node.group ? [node.group] : [])))];
  // Seeding keeps a plain graph still. It does not help nested groups, so they are laid out afresh.
  const seed = previous && !groups.length && graph.nodes.some((node) => previous[node.id]) ? previous : undefined;
  const leaf = (node: LayoutGraph["nodes"][number]): ElkNode => ({
    id: node.id,
    ...node.size,
    ...(seed ? (seed[node.id] ?? beside(node.id, graph, seed)) : {}),
  });
  const options = { ...(seed ? seeded : fresh), "elk.direction": graph.direction };
  const root: ElkNode = {
    id: "root",
    layoutOptions: groups.length ? { ...options, "elk.hierarchyHandling": "INCLUDE_CHILDREN" } : options,
    children: [
      ...graph.nodes.filter((node) => !node.group).map(leaf),
      ...groups.map((group) => ({
        id: `group:${group}`,
        layoutOptions: { ...options, "elk.padding": PADDING },
        children: graph.nodes.filter((node) => node.group === group).map(leaf),
      })),
    ],
    edges: graph.edges.map((edge, index) => ({ id: `e${index}`, sources: [edge.source], targets: [edge.target] })),
  };
  const result = await elk.layout(root);
  const found: Layout = { positions: {}, frames: {} };
  for (const child of result.children ?? []) {
    const at = { x: child.x ?? 0, y: child.y ?? 0 };
    if (!child.id.startsWith("group:")) {
      found.positions[child.id] = at;
      continue;
    }
    found.frames[child.id.slice("group:".length)] = { ...at, width: child.width ?? 0, height: child.height ?? 0 };
    for (const inner of child.children ?? [])
      found.positions[inner.id] = { x: at.x + (inner.x ?? 0), y: at.y + (inner.y ?? 0) };
  }
  return found;
}

/** Where a new node starts: after the last of its inputs, so that the interactive phases find its layer. */
function beside(id: string, graph: LayoutGraph, seed: Positions) {
  const inputs = graph.edges.filter((edge) => edge.target === id).map((edge) => ({ edge, at: seed[edge.source] }));
  const last = inputs.reduce<{ x: number; y: number; width: number; height: number } | null>((found, { edge, at }) => {
    const size = graph.nodes.find((node) => node.id === edge.source)?.size ?? { width: 0, height: 0 };
    if (!at) return found;
    const further = graph.direction === "RIGHT" ? !found || at.x > found.x : !found || at.y > found.y;
    return further ? { ...at, ...size } : found;
  }, null);
  if (!last) return { x: 0, y: Math.max(0, ...Object.values(seed).map((position) => position.y)) + 120 };
  return graph.direction === "RIGHT"
    ? { x: last.x + last.width + 80, y: last.y + 1 }
    : { x: last.x + 1, y: last.y + last.height + 80 };
}
