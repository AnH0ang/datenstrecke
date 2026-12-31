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
    /** The groups around it, from the outermost to its own. */
    groups?: string[] | undefined;
    inputs?: LayoutPort[] | undefined;
    outputs?: LayoutPort[] | undefined;
    /** A remark on this node. It has no wires and is placed right beside the node. */
    about?: string | undefined;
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
 * Where the cards are, and the way of each wire that has a card between its two ends: from its handle over every
 * bend to the other handle, as the layout computed it, before the cards snapped to the grid. A wire without a way
 * has nothing to go around, so it can run directly from one handle to the other.
 */
export type Layout = { positions: Positions; routes: Record<string, Point[]> };
export const routeKey = (edge: Edge) => `${edge.source}|${edge.from ?? ""}>${edge.target}|${edge.to ?? ""}`;

/**
 * Every position is a multiple of this, so that what was laid out and what was moved by hand line up. So is the
 * distance of every handle from the corner of its card: only then are two handles that the layout made level still
 * level after their cards snapped.
 */
export const GRID = 10;
// Two cards half way between two lines snap to the same side, whatever the last digit of their positions is.
export const snap = (value: number) => Math.round(value / GRID + 1e-6) * GRID;

/** How far a wire keeps away from the cards before and behind it where it turns. Its curve needs that much room. */
export const TURN = 30;

/** Room inside a group: for its title above, and around its members. */
const ROOM = { top: 44, left: 16, bottom: 16, right: 16 };

// Room for a curve between two layers, and less between neighbours of a layer. A flow alternates between datasets and
// transforms, so it has twice the layers of its steps: every node sits as far towards its inputs as it can,
// which puts what a transform writes right behind it.
const fresh = {
  "elk.algorithm": "layered",
  "elk.spacing.nodeNode": "40",
  "elk.layered.spacing.nodeNodeBetweenLayers": `${2 * TURN}`,
  // A wire that passes a card keeps two cells of the grid away from it. A card moves half a cell when it snaps.
  "elk.spacing.edgeNode": "20",
  "elk.layered.spacing.edgeNodeBetweenLayers": `${TURN}`,
  "elk.layered.layering.strategy": "LONGEST_PATH_SOURCE",
  "elk.padding": "[top=0,left=0,bottom=0,right=0]",
  // A remark is closer to its node than any other card is.
  "elk.spacing.commentNode": "20",
  "elk.spacing.commentComment": "20",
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
  /** Every group with the one around it. */
  const groups = new Map(
    graph.nodes.flatMap(({ groups = [] }) => groups.map((group, at) => [group, groups[at - 1]] as const)),
  );
  // Seeding keeps a plain graph still. It does not help nested groups, so they are laid out afresh.
  const seed = previous && !groups.size && graph.nodes.some((node) => previous[node.id]) ? previous : undefined;
  const byId = new Map(graph.nodes.map((node) => [node.id, node]));
  const placed = seed && seedAll(graph, seed);
  const down = graph.direction === "DOWN";
  const remarks = graph.nodes.filter((node) => {
    const about = byId.get(node.about ?? "");
    return about && about.groups?.at(-1) === node.groups?.at(-1);
  });
  const remarkPort = (id: string) => `${id}|about`;
  const leaf = (node: Node): ElkNode => ({
    id: node.id,
    ...node.size,
    ...(placed ? placed[node.id] : {}),
    ...(remarks.includes(node)
      ? { layoutOptions: { "elk.commentBox": "true" } }
      : {
          layoutOptions: { "elk.portConstraints": "FIXED_POS" },
          ports: [
            ...ports(node, graph.direction),
            // ELK knows what a remark is about by a wire of its own, which nobody sees.
            ...remarks
              .filter((remark) => remark.about === node.id)
              .map((remark) => ({
                id: remarkPort(remark.id),
                width: 0,
                height: 0,
                ...(down ? { x: 0, y: node.size.height / 2 } : { x: node.size.width / 2, y: 0 }),
                layoutOptions: { "elk.port.side": down ? "WEST" : "NORTH" },
              })),
          ],
        }),
  });
  // The way of a wire is read from the corner of the canvas, whichever groups it crosses.
  const options = { ...(seed ? seeded : fresh), "elk.direction": graph.direction, "elk.json.edgeCoords": "ROOT" };
  const wired: Record<string, Edge> = {};
  const padding = `[top=${ROOM.top},left=${ROOM.left},bottom=${ROOM.bottom},right=${ROOM.right}]`;
  const within = (outer?: string): ElkNode[] => [
    ...graph.nodes.filter((node) => node.groups?.at(-1) === outer).map(leaf),
    ...[...groups]
      .filter(([, around]) => around === outer)
      .map(([group]) => ({
        id: `group:${group}`,
        layoutOptions: { ...options, "elk.padding": padding },
        children: within(group),
      })),
  ];
  const root: ElkNode = {
    id: "root",
    layoutOptions: groups.size ? { ...options, "elk.hierarchyHandling": "INCLUDE_CHILDREN" } : options,
    children: within(),
    edges: graph.edges.flatMap((edge, index) => {
      const [source, target] = [byId.get(edge.source), byId.get(edge.target)];
      if (!source || !target) return [];
      const pick = (ports: LayoutPort[], wanted: string | undefined) =>
        (ports.find((port) => port.id === wanted) ?? ports[0])?.id ?? "";
      const [from, to] = [pick(outputsOf(source, down), edge.from), pick(inputsOf(target, down), edge.to)];
      wired[`e${index}`] = edge;
      return [{ id: `e${index}`, sources: [portOut(edge.source, from)], targets: [portIn(edge.target, to)] }];
    }),
  };
  root.edges?.push(...remarks.map(({ id }) => ({ id: `about:${id}`, sources: [id], targets: [remarkPort(id)] })));
  const result = await elk.layout(root);
  const found: Positions = {};
  // ELK says where a node is in its group.
  const place = ({ children = [] }: ElkNode, corner: Point) => {
    for (const child of children) {
      const at = { x: corner.x + (child.x ?? 0), y: corner.y + (child.y ?? 0) };
      if (child.id.startsWith("group:")) place(child, at);
      else found[child.id] = { x: snap(at.x), y: snap(at.y) };
    }
  };
  place(result, { x: 0, y: 0 });
  const routes: Layout["routes"] = {};
  for (const edge of edgesOf(result)) {
    const [section, ...more] = edge.sections ?? [];
    const drawn = wired[edge.id];
    if (!section || more.length || !drawn || !blocked(drawn, graph, found)) continue;
    routes[routeKey(drawn)] = [section.startPoint, ...(section.bendPoints ?? []), section.endPoint];
  }
  return seed ? stay({ positions: found, routes }, seed) : { positions: found, routes };
}

/**
 * ELK starts every graph at zero, so a new card above the others pushes all of them down. This moves the graph back
 * to where most of its cards were.
 */
function stay({ positions, routes }: Layout, before: Positions): Layout {
  const kept = Object.keys(before).filter((id) => positions[id]);
  const usual = (axis: "x" | "y") => {
    const counts = new Map<number, number>();
    for (const id of kept) {
      const by = before[id]![axis] - positions[id]![axis];
      counts.set(by, (counts.get(by) ?? 0) + 1);
    }
    return [...counts].reduce((best, next) => (next[1] > best[1] ? next : best), [0, 0])[0];
  };
  const by = { x: usual("x"), y: usual("y") };
  if (!by.x && !by.y) return { positions, routes };
  const shift = (point: Point) => ({ x: point.x + by.x, y: point.y + by.y });
  return {
    positions: Object.fromEntries(Object.entries(positions).map(([id, point]) => [id, shift(point)])),
    routes: Object.fromEntries(Object.entries(routes).map(([key, points]) => [key, points.map(shift)])),
  };
}

const portAt = (ports: LayoutPort[], wanted: string | undefined) =>
  (ports.find((port) => port.id === wanted) ?? ports[0])?.at ?? 0;

/** Whether a card reaches into the box between the two handles of a wire, where a direct wire would run. */
function blocked(edge: Edge, graph: LayoutGraph, positions: Positions): boolean {
  const down = graph.direction === "DOWN";
  const [main, cross] = down ? (["y", "x"] as const) : (["x", "y"] as const);
  const [length, breadth] = down ? (["height", "width"] as const) : (["width", "height"] as const);
  const [source, target] = [edge.source, edge.target].map((id) => graph.nodes.find((node) => node.id === id));
  const [from, to] = [positions[edge.source], positions[edge.target]];
  if (!source || !target || !from || !to) return false;
  const ends = [
    from[cross] + portAt(outputsOf(source, down), edge.from),
    to[cross] + portAt(inputsOf(target, down), edge.to),
  ];
  // Cards of one layer can differ by a cell in their length. A wire is still level with its handle that close to it.
  const [start, end] = [from[main] + source.size[length] + GRID, to[main] - GRID];
  const [low, high] = [Math.min(...ends) - GRID, Math.max(...ends) + GRID];
  return graph.nodes.some((node) => {
    const at = positions[node.id];
    return (
      at &&
      node !== source &&
      node !== target &&
      at[main] < end &&
      at[main] + node.size[length] > start &&
      at[cross] < high &&
      at[cross] + node.size[breadth] > low
    );
  });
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

/**
 * Where a new node starts: after the last of its inputs, so that the interactive phases find its layer, and with
 * its handle level with the one it reads from, so that the wire between them is straight.
 */
function beside(id: string, graph: LayoutGraph, seed: Positions) {
  const down = graph.direction === "DOWN";
  const own = graph.nodes.find((node) => node.id === id);
  let last: { at: Point; size: Size; shift: number } | null = null;
  for (const edge of graph.edges) {
    const [at, source] = [seed[edge.source], graph.nodes.find((node) => node.id === edge.source)];
    if (edge.target !== id || !own || !at || !source) continue;
    if (last && (down ? at.y <= last.at.y : at.x <= last.at.x)) continue;
    const shift = portAt(outputsOf(source, down), edge.from) - portAt(inputsOf(own, down), edge.to);
    last = { at, size: source.size, shift };
  }
  if (!last) return { x: 0, y: Math.max(0, ...Object.values(seed).map((position) => position.y)) + 120 };
  const { at, size, shift } = last;
  return down
    ? { x: at.x + shift + 1, y: at.y + size.height + 2 * TURN }
    : { x: at.x + size.width + 2 * TURN, y: at.y + shift + 1 };
}
