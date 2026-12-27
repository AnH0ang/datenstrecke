import { expect, it } from "vitest";

import type { Branch } from "./report";
import { treePlace } from "./tree";

const node = (parent: number | null, rule: string): Branch => ({
  parent,
  rule,
  rows: 1,
  value: 0,
  label: "",
  leaf: false,
});

it("puts a node between its branches and gives each leaf a line", () => {
  const { placed, lines, depth } = treePlace([
    node(null, ""),
    node(0, "a ≤ 1"),
    node(1, "b ≤ 2"),
    node(1, "b > 2"),
    node(0, "a > 1"),
  ]);
  expect([lines, depth]).toEqual([3, 2]);
  expect(placed.map((item) => item.line)).toEqual([1.25, 0.5, 0, 1, 2]);
  expect(placed[3]?.path).toEqual(["a ≤ 1", "b > 2"]);
});

it("draws a tree that never decides anything", () => {
  expect(treePlace([node(null, "")])).toMatchObject({ lines: 1, depth: 0 });
});
