import ELK from "elkjs/lib/elk.bundled.js";
import { expect, test } from "vitest";

import { frameAround, GRID, layout, type LayoutGraph, routeKey } from "./layout";

const size = { width: 240, height: 80 };
const graph: LayoutGraph = {
  nodes: ["a", "b", "c", "d", "e"].map((id) => ({ id, size })),
  edges: [
    { source: "a", target: "c" },
    { source: "b", target: "c" },
    { source: "c", target: "d" },
    { source: "c", target: "e" },
  ],
  direction: "RIGHT",
};

test("a node sits to the right of its inputs", async () => {
  const { positions } = await layout(new ELK(), graph);
  for (const edge of graph.edges) {
    expect(positions[edge.target]!.x).toBeGreaterThanOrEqual(positions[edge.source]!.x + size.width);
  }
});

test("every position is on the grid", async () => {
  const { positions } = await layout(new ELK(), graph);
  for (const { x, y } of Object.values(positions)) expect([x % GRID, y % GRID]).toEqual([0, 0]);
});

test("a chain is a straight line, in both directions", async () => {
  const chain = { ...graph, edges: [0, 1, 2, 3].map((at) => ({ source: "abcde"[at]!, target: "abcde"[at + 1]! })) };
  const { positions: right } = await layout(new ELK(), chain);
  expect(new Set(Object.values(right).map((at) => at.y)).size).toBe(1);
  const { positions: down } = await layout(new ELK(), { ...chain, direction: "DOWN" });
  expect(new Set(Object.values(down).map((at) => at.x)).size).toBe(1);
});

test("handles that are level stay level when their cards snap to the grid", async () => {
  // Cards of three heights, so that a handle in the middle is at 40, at 30 and at 50.
  const heights = [80, 60, 80, 100, 80];
  const uneven: LayoutGraph = {
    direction: "RIGHT",
    nodes: heights.map((height, at) => ({ id: "abcde"[at]!, size: { width: 200, height } })),
    edges: [0, 1, 2, 3].map((at) => ({ source: "abcde"[at]!, target: "abcde"[at + 1]! })),
  };
  const { positions } = await layout(new ELK(), uneven);
  expect(new Set(uneven.nodes.map(({ id, size }) => positions[id]!.y + size.height / 2)).size).toBe(1);
});

test("a wire is straight where its handles are", async () => {
  // The two outputs of a leave at a third and at two thirds of its height. Each of b and c is level with its own.
  const split: LayoutGraph = {
    direction: "RIGHT",
    nodes: [
      {
        id: "a",
        size: { width: 240, height: 120 },
        outputs: [
          { id: "train", at: 40 },
          { id: "test", at: 80 },
        ],
      },
      { id: "b", size },
      { id: "c", size },
    ],
    edges: [
      { source: "a", target: "b", from: "train" },
      { source: "a", target: "c", from: "test" },
    ],
  };
  const { positions } = await layout(new ELK(), split);
  expect(positions.b!.y).toBeLessThan(positions.c!.y);
  expect(positions.b!.y + size.height / 2).toBeLessThan(positions.a!.y + 60);
  expect(positions.c!.y + size.height / 2).toBeGreaterThan(positions.a!.y + 60);
});

test("two inputs arrive at the handles of their ports", async () => {
  // c lists its two inputs below its title. The upper one comes from the upper card.
  const join: LayoutGraph = {
    direction: "RIGHT",
    nodes: [
      { id: "a", size },
      { id: "b", size },
      {
        id: "c",
        size: { width: 200, height: 100 },
        inputs: [
          { id: "data", at: 50 },
          { id: "other", at: 70 },
        ],
      },
    ],
    edges: [
      { source: "b", target: "c", to: "other" },
      { source: "a", target: "c", to: "data" },
    ],
  };
  const { positions } = await layout(new ELK(), join);
  expect(positions.a!.y).toBeLessThan(positions.b!.y);
});

test("adding a node moves none of the others", async () => {
  const elk = new ELK();
  const { positions: before } = await layout(elk, graph);
  const more = {
    ...graph,
    nodes: [...graph.nodes, { id: "f", size }],
    edges: [...graph.edges, { source: "d", target: "f" }],
  };
  const { positions: after } = await layout(elk, more, before);
  for (const { id } of graph.nodes) expect(after[id]).toEqual(before[id]);
  expect(after.f!.x).toBeGreaterThan(after.d!.x);
});

test("a node that starts out above the others stays there and moves none of them", async () => {
  const before = (await layout(new ELK(), graph)).positions;
  const more: LayoutGraph = {
    ...graph,
    nodes: [...graph.nodes, { id: "new", size }],
    edges: [...graph.edges, { source: "a", target: "new" }],
  };
  const start = { x: before.c!.x, y: Math.min(...Object.values(before).map((at) => at.y)) - 200 };
  const { positions } = await layout(new ELK(), more, { ...before, new: start });
  for (const { id } of graph.nodes) expect(positions[id]).toEqual(before[id]);
  expect(positions.new!.y + size.height).toBeLessThanOrEqual(before.c!.y);
  expect(positions.new!.x).toBe(before.c!.x);
});

test("a new node is level with the handle that it reads from", async () => {
  const elk = new ELK();
  for (const direction of ["RIGHT", "DOWN"] as const) {
    const { positions: before } = await layout(elk, { ...graph, direction });
    const small = { width: 180, height: 60 };
    const more: LayoutGraph = {
      nodes: [...graph.nodes, { id: "f", size: small }],
      edges: [...graph.edges, { source: "d", target: "f" }],
      direction,
    };
    const { positions: after } = await layout(elk, more, before);
    if (direction === "RIGHT") expect(after.f!.y + small.height / 2).toBe(after.d!.y + size.height / 2);
    else expect(after.f!.x + small.width / 2).toBe(after.d!.x + size.width / 2);
  }
});

test("a new node that reads another new node sits behind it", async () => {
  // A new transform f comes with the dataset g that it writes.
  const elk = new ELK();
  const { positions: before } = await layout(elk, graph);
  const more = {
    ...graph,
    nodes: [...graph.nodes, { id: "g", size }, { id: "f", size }],
    edges: [...graph.edges, { source: "f", target: "g" }, { source: "d", target: "f" }],
  };
  const { positions: after } = await layout(elk, more, before);
  for (const { id } of graph.nodes) expect(after[id]).toEqual(before[id]);
  expect(after.f!.x).toBeGreaterThan(after.d!.x);
  expect(after.g!.x).toBeGreaterThan(after.f!.x);
});

test("a group is a frame around its members only", async () => {
  const grouped = {
    ...graph,
    nodes: graph.nodes.map((node) => ({ ...node, groups: "de".includes(node.id) ? ["end"] : [] })),
  };
  const { positions } = await layout(new ELK(), grouped);
  const frame = frameAround([positions.d!, positions.e!].map((at) => ({ ...at, ...size })));
  const inside = Object.entries(positions).filter(
    ([, at]) =>
      at.x >= frame.x &&
      at.y >= frame.y &&
      at.x + size.width <= frame.x + frame.width &&
      at.y + size.height <= frame.y + frame.height,
  );
  expect(inside.map(([id]) => id).toSorted()).toEqual(["d", "e"]);
  // Nothing else touches the frame either.
  for (const id of ["a", "b", "c"]) expect(positions[id]!.x + size.width).toBeLessThan(frame.x);
});

test("a group in a group is a frame in a frame", async () => {
  const groups: Record<string, string[]> = { c: ["end"], d: ["end", "end/last"], e: ["end", "end/last"] };
  const nested = { ...graph, nodes: graph.nodes.map((node) => ({ ...node, groups: groups[node.id] })) };
  for (const direction of ["RIGHT", "DOWN"] as const) {
    const { positions } = await layout(new ELK(), { ...nested, direction });
    const box = (id: string) => ({ ...positions[id]!, ...size });
    const inner = frameAround([box("d"), box("e")]);
    const outer = frameAround([box("c"), inner]);
    const apart = (one: typeof inner, other: typeof inner) =>
      one.x + one.width <= other.x ||
      other.x + other.width <= one.x ||
      one.y + one.height <= other.y ||
      other.y + other.height <= one.y;
    expect(apart(box("c"), inner)).toBe(true);
    for (const id of ["a", "b"]) expect(apart(box(id), outer)).toBe(true);
    for (const id of "abcde") expect([box(id).x % GRID, box(id).y % GRID]).toEqual([0, 0]);
  }
});

test("a wire that passes a card goes around it", async () => {
  // a feeds b and, past b and c, also d. The long wire must not run behind b and c.
  const long: LayoutGraph = {
    direction: "RIGHT",
    nodes: ["a", "b", "c", "d"].map((id) => ({ id, size })),
    edges: [
      { source: "a", target: "b" },
      { source: "b", target: "c" },
      { source: "c", target: "d" },
      { source: "a", target: "d" },
    ],
  };
  const { positions, routes } = await layout(new ELK(), long);
  const way = routes[routeKey({ source: "a", target: "d" })]!;
  expect(way.length).toBeGreaterThan(2);
  // Every stretch of the way stays out of the two cards in between, with room for a card that snaps to the grid.
  const stretches = way.slice(1).map((to, at) => [way[at]!, to] as const);
  for (const id of ["b", "c"]) {
    const box = { ...positions[id]!, ...size };
    for (const [from, to] of stretches) {
      const apart =
        Math.max(from.x, to.x) < box.x ||
        Math.min(from.x, to.x) > box.x + box.width ||
        Math.max(from.y, to.y) < box.y ||
        Math.min(from.y, to.y) > box.y + box.height;
      expect(apart).toBe(true);
    }
  }
  // A wire between neighbours has nothing to go around.
  expect(Object.keys(routes)).toHaveLength(1);
});

test("a remark stands right beside its node, and moves no other card", async () => {
  const about = { id: "n", size: { width: 240, height: 60 }, about: "d" };
  const { positions, routes } = await layout(new ELK(), { ...graph, nodes: [...graph.nodes, about] });
  expect(Math.abs(positions.d!.y - positions.n!.y)).toBeLessThanOrEqual(size.height + 20);
  expect(positions.n!.x).toBe(positions.d!.x);
  expect(Object.keys(positions).toSorted()).toEqual(["a", "b", "c", "d", "e", "n"]);
  expect(Object.keys(routes).some((key) => key.includes("n|"))).toBe(false);
});
