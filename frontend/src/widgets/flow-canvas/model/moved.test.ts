import { expect, test } from "vitest";

import type { LayoutGraph } from "@/shared/lib/layout";

import { follow } from "./moved";

const size = { width: 240, height: 80 };
const graph: LayoutGraph = {
  direction: "RIGHT",
  nodes: ["a", "b", "c"].map((id) => ({ id, size })),
  edges: [
    { source: "a", target: "b" },
    { source: "b", target: "c" },
  ],
};
const before = { a: { x: 0, y: 0 }, b: { x: 320, y: 0 } };
const after = { ...before, c: { x: 640, y: 0 } };

test("a new node comes along with an input that was moved", () => {
  expect(follow(graph, before, after, { b: { x: 400, y: 200 } })).toEqual({ c: { x: 720, y: 200 } });
});

test("a new node stays where the layout puts it when its input was not moved", () => {
  expect(follow(graph, before, after, { a: { x: -200, y: 40 } })).toEqual({});
});

test("only new nodes follow", () => {
  expect(follow(graph, after, after, { b: { x: 400, y: 200 } })).toEqual({});
});
