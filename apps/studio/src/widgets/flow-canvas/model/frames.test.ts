import { expect, test } from "vitest";

import { framesOf } from "./frames";

const box = (x: number, y: number) => ({ x, y, width: 200, height: 80 });

test("a frame stands around its members and the frames in it, and is drawn before them", () => {
  const frames = framesOf([
    { groups: ["a", "a/b"], box: box(300, 0) },
    { groups: ["a"], box: box(0, 0) },
    { groups: ["a", "a/b", "a/b/c"], box: box(600, 200) },
    { groups: [], box: box(-900, -900) },
  ]);
  expect(frames.map(({ group, around, depth }) => [group, around, depth])).toEqual([
    ["a", undefined, 0],
    ["a/b", "a", 1],
    ["a/b/c", "a/b", 2],
  ]);
  const [outer, middle, inner] = frames;
  expect(outer!.x).toBeLessThan(0);
  expect(middle!.x).toBeGreaterThan(200);
  for (const [around, inside] of [
    [outer!, middle!],
    [middle!, inner!],
  ] as const) {
    expect(inside.x).toBeGreaterThan(around.x);
    // The title of the outer frame stays free.
    expect(inside.y - around.y).toBeGreaterThanOrEqual(40);
    expect(inside.x + inside.width).toBeLessThan(around.x + around.width);
    expect(inside.y + inside.height).toBeLessThan(around.y + around.height);
  }
});
