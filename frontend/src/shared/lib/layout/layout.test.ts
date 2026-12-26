import ELK from "elkjs/lib/elk.bundled.js";
import { expect, test } from "vitest";

import { frameAround, GRID, layout, type LayoutGraph } from "./layout";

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
  const positions = await layout(new ELK(), graph);
  for (const edge of graph.edges) {
    expect(positions[edge.target]!.x).toBeGreaterThanOrEqual(positions[edge.source]!.x + size.width);
  }
});

test("every position is on the grid", async () => {
  const positions = await layout(new ELK(), graph);
  for (const { x, y } of Object.values(positions)) expect([x % GRID, y % GRID]).toEqual([0, 0]);
});

test("a chain is a straight line, in both directions", async () => {
  const chain = { ...graph, edges: [0, 1, 2, 3].map((at) => ({ source: "abcde"[at]!, target: "abcde"[at + 1]! })) };
  const right = await layout(new ELK(), chain);
  expect(new Set(Object.values(right).map((at) => at.y)).size).toBe(1);
  const down = await layout(new ELK(), { ...chain, direction: "DOWN" });
  expect(new Set(Object.values(down).map((at) => at.x)).size).toBe(1);
});

test("a wire from a named output is straight where its handle is", async () => {
  // The two outputs of a leave at a third and at two thirds of its height. Each of b and c is level with its own.
  const split: LayoutGraph = {
    direction: "RIGHT",
    nodes: [
      { id: "a", size: { width: 240, height: 120 }, outputs: ["train", "test"] },
      { id: "b", size },
      { id: "c", size },
    ],
    edges: [
      { source: "a", target: "b", output: "train" },
      { source: "a", target: "c", output: "test" },
    ],
  };
  const positions = await layout(new ELK(), split);
  expect(positions.b!.y).toBeLessThan(positions.c!.y);
  expect(positions.b!.y + size.height / 2).toBeLessThan(positions.a!.y + 60);
  expect(positions.c!.y + size.height / 2).toBeGreaterThan(positions.a!.y + 60);
});

test("adding a node moves none of the others", async () => {
  const elk = new ELK();
  const before = await layout(elk, graph);
  const more = {
    ...graph,
    nodes: [...graph.nodes, { id: "f", size }],
    edges: [...graph.edges, { source: "d", target: "f" }],
  };
  const after = await layout(elk, more, before);
  for (const { id } of graph.nodes) expect(after[id]).toEqual(before[id]);
  expect(after.f!.x).toBeGreaterThan(after.d!.x);
});

test("a group is a frame around its members only", async () => {
  const grouped = {
    ...graph,
    nodes: graph.nodes.map((node) => ({ ...node, group: "de".includes(node.id) ? "end" : undefined })),
  };
  const positions = await layout(new ELK(), grouped);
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
