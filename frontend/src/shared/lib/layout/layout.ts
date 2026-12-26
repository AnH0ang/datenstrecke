import type { ELK, ElkNode, ElkPort } from "elkjs/lib/elk-api";

export type Size = { width: number; height: number };
export type Direction = "RIGHT" | "DOWN";
export type LayoutGraph = {
  /** Output names, in the order of their handles. One unnamed output is the default. */
  nodes: { id: string; size: Size; group?: string | undefined; outputs?: string[] | undefined }[];
  edges: { source: string; target: string; output?: string | undefined }[];
  direction: Direction;
};
export type Positions = Record<string, { x: number; y: number }>;
export type Frame = { x: number; y: number; width: number; height: number };

/**
 * Every position is a multiple of this, so that what was laid out and what was moved by hand line up.
 * It is fine enough for a card and a lower stub to be level at their handles.
 */
export const GRID = 10;
const snap = (value: number) => Math.round(value / GRID) * GRID;

/** Room inside a group: for its title above, and around its members. */
const ROOM = { top: 40, left: 20, bottom: 20, right: 20 };

// Two cells of the canvas grid between layers, one between neighbours.
const fresh = {
  "elk.algorithm": "layered",
  "elk.spacing.nodeNode": "40",
  "elk.layered.spacing.nodeNodeBetweenLayers": "80",
  "elk.padding": "[top=0,left=0,bottom=0,right=0]",
};

// Seeded with the positions on screen, every phase keeps what is already placed.
const seeded = {
  ...fresh,
  "elk.layered.cycleBreaking.strategy": "INTERACTIVE",
  "elk.layered.layering.strategy": "INTERACTIVE",
  "elk.layered.crossingMinimization.strategy": "INTERACTIVE",
  "elk.layered.nodePlacement.strategy": "INTERACTIVE",
};

type Node = LayoutGraph["nodes"][number];
const outputsOf = (node: Node) => (node.outputs?.length ? node.outputs : [""]);
const portIn = (id: string) => `${id}|in`;
const portOut = (id: string, output: string) => `${id}|out|${output}`;

/**
 * How far along its side an output leaves a card: each in the middle of its equal share of the side.
 * Two outputs leave at a quarter and at three quarters, which is on the grid for every size of card.
 */
export const outputShare = (index: number, count: number) => (2 * index + 1) / (2 * count);

/**
 * Where the wires meet a card: one input in the middle of the near side, the outputs spread over the far side.
 * With them, ELK lines up the ends of a wire. Without them it lines up cards, and every wire gets a small kink.
 */
function ports(node: Node, direction: Direction): ElkPort[] {
  const { width, height } = node.size;
  const down = direction === "DOWN";
  const outputs = outputsOf(node);
  const point = { width: 0, height: 0 };
  return [
    {
      id: portIn(node.id),
      ...point,
      ...(down ? { x: width / 2, y: 0 } : { x: 0, y: height / 2 }),
      layoutOptions: { "elk.port.side": down ? "NORTH" : "WEST" },
    },
    ...outputs.map((output, index) => {
      const share = outputShare(index, outputs.length);
      return {
        id: portOut(node.id, output),
        ...point,
        ...(down ? { x: width * share, y: height } : { x: width, y: height * share }),
        layoutOptions: { "elk.port.side": down ? "SOUTH" : "EAST" },
      };
    }),
  ];
}

/** The frame of a group: the box around its members, with room for the title. */
export function frameAround(members: (Size & { x: number; y: number })[]): Frame {
  const left = Math.min(...members.map((box) => box.x));
  const top = Math.min(...members.map((box) => box.y));
  const right = Math.max(...members.map((box) => box.x + box.width));
  const bottom = Math.max(...members.map((box) => box.y + box.height));
  return {
    x: left - ROOM.left,
    y: top - ROOM.top,
    width: right - left + ROOM.left + ROOM.right,
    height: bottom - top + ROOM.top + ROOM.bottom,
  };
}

/** A function of the files. Coordinates never reach a file or the server. */
export async function layout(elk: ELK, graph: LayoutGraph, previous?: Positions): Promise<Positions> {
  const groups = [...new Set(graph.nodes.flatMap((node) => (node.group ? [node.group] : [])))];
  // Seeding keeps a plain graph still. It does not help nested groups, so they are laid out afresh.
  const seed = previous && !groups.length && graph.nodes.some((node) => previous[node.id]) ? previous : undefined;
  const byId = new Map(graph.nodes.map((node) => [node.id, node]));
  const leaf = (node: Node): ElkNode => ({
    id: node.id,
    ...node.size,
    ...(seed ? (seed[node.id] ?? beside(node.id, graph, seed)) : {}),
    layoutOptions: { "elk.portConstraints": "FIXED_POS" },
    ports: ports(node, graph.direction),
  });
  const options = { ...(seed ? seeded : fresh), "elk.direction": graph.direction };
  const padding = `[top=${ROOM.top},left=${ROOM.left},bottom=${ROOM.bottom},right=${ROOM.right}]`;
  const root: ElkNode = {
    id: "root",
    layoutOptions: groups.length ? { ...options, "elk.hierarchyHandling": "INCLUDE_CHILDREN" } : options,
    children: [
      ...graph.nodes.filter((node) => !node.group).map(leaf),
      ...groups.map((group) => ({
        id: `group:${group}`,
        layoutOptions: { ...options, "elk.padding": padding },
        children: graph.nodes.filter((node) => node.group === group).map(leaf),
      })),
    ],
    edges: graph.edges.flatMap((edge, index) => {
      const source = byId.get(edge.source);
      if (!source || !byId.has(edge.target)) return [];
      const outputs = outputsOf(source);
      const output = edge.output !== undefined && outputs.includes(edge.output) ? edge.output : (outputs[0] ?? "");
      return [{ id: `e${index}`, sources: [portOut(edge.source, output)], targets: [portIn(edge.target)] }];
    }),
  };
  const result = await elk.layout(root);
  const found: Positions = {};
  for (const child of result.children ?? []) {
    const at = { x: child.x ?? 0, y: child.y ?? 0 };
    if (!child.id.startsWith("group:")) {
      found[child.id] = { x: snap(at.x), y: snap(at.y) };
      continue;
    }
    for (const inner of child.children ?? [])
      found[inner.id] = { x: snap(at.x + (inner.x ?? 0)), y: snap(at.y + (inner.y ?? 0)) };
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
