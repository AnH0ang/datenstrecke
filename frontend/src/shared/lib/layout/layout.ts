import type { ELK, ElkNode, ElkPort } from "elkjs/lib/elk-api";

export type Size = { width: number; height: number };
export type Direction = "RIGHT" | "DOWN";
/** Where a wire meets a card: the name of the handle and its distance from the start of its side. */
export type LayoutPort = { id: string; at: number };
export type LayoutGraph = {
  /** The handles on the near and on the far side. Without them a card has one in the middle of each side. */
  nodes: {
    id: string;
    size: Size;
    group?: string | undefined;
    inputs?: LayoutPort[] | undefined;
    outputs?: LayoutPort[] | undefined;
  }[];
  /** `from` and `to` name the handles. Without them a wire takes the first of each side. */
  edges: { source: string; target: string; from?: string | undefined; to?: string | undefined }[];
  direction: Direction;
};
export type Point = { x: number; y: number };
export type Positions = Record<string, Point>;
export type Frame = { x: number; y: number; width: number; height: number };
type Edge = LayoutGraph["edges"][number];
/**
 * Where the cards are, and the way of each wire around them: from its handle over every bend to the other handle.
 * A way is as the layout computed it, before a card snapped to the grid. A wire without one has none to follow.
 */
export type Layout = { positions: Positions; routes: Record<string, Point[]> };
export const routeKey = (edge: Edge) => `${edge.source}|${edge.from ?? ""}>${edge.target}|${edge.to ?? ""}`;

/** Every position is a multiple of this, so that what was laid out and what was moved by hand line up. */
export const GRID = 20;
const snap = (value: number) => Math.round(value / GRID) * GRID;

/** Room inside a group: for its title above, and around its members. */
const ROOM = { top: 44, left: 16, bottom: 16, right: 16 };

// Two cells of the canvas grid between layers and between neighbours. A flow alternates between data nodes and
// transforms, so it has twice the layers of its steps: every node sits as far towards its inputs as it can,
// which puts what a transform writes right behind it.
const fresh = {
  "elk.algorithm": "layered",
  "elk.spacing.nodeNode": "40",
  "elk.layered.spacing.nodeNodeBetweenLayers": "40",
  // A wire that passes a card keeps a cell of the grid away from it. A card moves half a cell when it snaps.
  "elk.spacing.edgeNode": "20",
  "elk.layered.spacing.edgeNodeBetweenLayers": "20",
  "elk.layered.layering.strategy": "LONGEST_PATH_SOURCE",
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
const portIn = (id: string, port: string) => `${id}|in|${port}`;
const portOut = (id: string, port: string) => `${id}|out|${port}`;
const inputsOf = (node: Node, down: boolean): LayoutPort[] =>
  node.inputs?.length ? node.inputs : [{ id: "", at: (down ? node.size.width : node.size.height) / 2 }];
const outputsOf = (node: Node, down: boolean): LayoutPort[] =>
  node.outputs?.length ? node.outputs : [{ id: "", at: (down ? node.size.width : node.size.height) / 2 }];

/**
 * Where the wires meet a card: the inputs on the near side, the outputs on the far side, each where its handle is.
 * With them, ELK lines up the ends of a wire. Without them it lines up cards, and every wire gets a small kink.
 */
function ports(node: Node, direction: Direction): ElkPort[] {
  const { width, height } = node.size;
  const down = direction === "DOWN";
  const point = { width: 0, height: 0 };
  return [
    ...inputsOf(node, down).map((port) => ({
      id: portIn(node.id, port.id),
      ...point,
      ...(down ? { x: port.at, y: 0 } : { x: 0, y: port.at }),
      layoutOptions: { "elk.port.side": down ? "NORTH" : "WEST" },
    })),
    ...outputsOf(node, down).map((port) => ({
      id: portOut(node.id, port.id),
      ...point,
      ...(down ? { x: port.at, y: height } : { x: width, y: port.at }),
      layoutOptions: { "elk.port.side": down ? "SOUTH" : "EAST" },
    })),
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
export async function layout(elk: ELK, graph: LayoutGraph, previous?: Positions): Promise<Layout> {
  const groups = [...new Set(graph.nodes.flatMap((node) => (node.group ? [node.group] : [])))];
  // Seeding keeps a plain graph still. It does not help nested groups, so they are laid out afresh.
  const seed = previous && !groups.length && graph.nodes.some((node) => previous[node.id]) ? previous : undefined;
  const byId = new Map(graph.nodes.map((node) => [node.id, node]));
  const placed = seed && seedAll(graph, seed);
  const leaf = (node: Node): ElkNode => ({
    id: node.id,
    ...node.size,
    ...(placed ? placed[node.id] : {}),
    layoutOptions: { "elk.portConstraints": "FIXED_POS" },
    ports: ports(node, graph.direction),
  });
  // The way of a wire is read from the corner of the canvas, whichever groups it crosses.
  const options = { ...(seed ? seeded : fresh), "elk.direction": graph.direction, "elk.json.edgeCoords": "ROOT" };
  const wired: Record<string, Edge> = {};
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
      const [source, target] = [byId.get(edge.source), byId.get(edge.target)];
      if (!source || !target) return [];
      const down = graph.direction === "DOWN";
      const pick = (ports: LayoutPort[], wanted: string | undefined) =>
        (ports.find((port) => port.id === wanted) ?? ports[0])?.id ?? "";
      const [from, to] = [pick(outputsOf(source, down), edge.from), pick(inputsOf(target, down), edge.to)];
      wired[`e${index}`] = edge;
      return [{ id: `e${index}`, sources: [portOut(edge.source, from)], targets: [portIn(edge.target, to)] }];
    }),
  };
  const result = await elk.layout(root);
  const routes: Layout["routes"] = {};
  for (const edge of edgesOf(result)) {
    const [section, ...more] = edge.sections ?? [];
    const drawn = wired[edge.id];
    if (!section || more.length || !drawn) continue;
    routes[routeKey(drawn)] = [section.startPoint, ...(section.bendPoints ?? []), section.endPoint];
  }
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
  return { positions: found, routes };
}

/** ELK hands a wire back at the group that holds its two ends. */
const edgesOf = (node: ElkNode): NonNullable<ElkNode["edges"]> => [
  ...(node.edges ?? []),
  ...(node.children ?? []).flatMap(edgesOf),
];

/**
 * A place for every node, new ones included. A new transform comes with what it writes, so a new node may read
 * another new node: each is placed after its inputs have a place.
 */
function seedAll(graph: LayoutGraph, seed: Positions): Positions {
  const placed: Positions = { ...seed };
  let waiting = graph.nodes.filter((node) => !placed[node.id]);
  while (waiting.length) {
    const ready = waiting.filter((node) =>
      graph.edges.every(
        (edge) => edge.target !== node.id || placed[edge.source] || !waiting.some((other) => other.id === edge.source),
      ),
    );
    // A cycle among new nodes has no first one. They are placed in the order of the file.
    for (const node of ready.length ? ready : waiting.slice(0, 1)) placed[node.id] = beside(node.id, graph, placed);
    waiting = waiting.filter((node) => !placed[node.id]);
  }
  return placed;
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
    ? { x: last.x + last.width + 40, y: last.y + 1 }
    : { x: last.x + 1, y: last.y + last.height + 40 };
}
