import ELK from "elkjs/lib/elk.bundled.js";
import { expect, test } from "vitest";

import { layout, type LayoutGraph } from "./layout";

const size = { width: 220, height: 72 };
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

test("a group is a frame around its members only", async () => {
  const grouped = {
    ...graph,
    nodes: graph.nodes.map((node) => ({ ...node, group: "de".includes(node.id) ? "end" : undefined })),
  };
  const { positions, frames } = await layout(new ELK(), grouped);
  const frame = frames.end!;
  const inside = Object.entries(positions).filter(
    ([, at]) =>
      at.x >= frame.x &&
      at.y >= frame.y &&
      at.x + size.width <= frame.x + frame.width &&
      at.y + size.height <= frame.y + frame.height,
  );
  expect(inside.map(([id]) => id).toSorted()).toEqual(["d", "e"]);
});
