import { describe, expect, test } from "vitest";

import { idsFollow, runsOf, stepsInsert, stepsMove, stepsSet, stepsSettle } from "./steps";

/** `a:x` is a step a in the group x. */
const list = (text: string) =>
  text.split(" ").map((item) => {
    const [name = "", group] = item.split(":");
    return { filter: name, ...(group ? { group } : {}) };
  });
const shown = (ops: Record<string, unknown>[]) =>
  ops.map((op) => [op.filter, op.group].filter(Boolean).join(":")).join(" ");

test("steps in a row with one group are one run", () => {
  expect(runsOf(list("a b:x c:x d e:x"))).toEqual([
    { group: "", start: 0, end: 0 },
    { group: "x", start: 1, end: 2 },
    { group: "", start: 3, end: 3 },
    { group: "x", start: 4, end: 4 },
  ]);
});

test("a field that is taken away leaves no trace", () => {
  const off = stepsSet(list("a b c"), [0, 2], { enabled: false });
  expect(off.map((op) => "enabled" in op)).toEqual([true, false, true]);
  expect(stepsSet(off, [0, 2], { enabled: undefined })).toEqual(list("a b c"));
});

describe("moving", () => {
  test.each([
    ["a b c d", [1], 1, 3, "a c d b", 3],
    ["a b c d", [3], 3, 1, "a d b c", 1],
    ["a b c d", [0, 1], 0, 2, "c a b d", 1],
    ["a b c d e", [1, 3], 3, 0, "b d a c e", 0],
    ["a b c d e", [1, 3], 1, 4, "a c e b d", 3],
  ])("%s: %j from %i to %i gives %s", (ops, picked, from, to, expected, start) => {
    const moved = stepsMove(list(ops), picked, from, to);
    expect([shown(moved.ops), moved.start]).toEqual([expected, start]);
  });

  test("a step joins the group that it is dropped into, and leaves the one that it is dragged out of", () => {
    expect(shown(stepsSettle(list("a:x d b:x"), 1, 1))).toBe("a:x d:x b:x");
    expect(shown(stepsSettle(list("a:x b:x d c:x"), 3, 1))).toBe("a:x b:x d c");
    // At the edge of a group a step stays what it was, and a whole group moves as it is.
    expect(shown(stepsSettle(list("d a:x b:x"), 0, 1))).toBe("d a:x b:x");
    expect(shown(stepsSettle(list("d a:x b:x"), 1, 2))).toBe("d a:x b:x");
  });
});

test("a step that is added inside a group belongs to it", () => {
  expect(shown(stepsInsert(list("a:x b:x c"), 1, list("n")))).toBe("a:x n:x b:x c");
  expect(shown(stepsInsert(list("a:x b:x c"), 2, list("n")))).toBe("a:x b:x n c");
});

test.each([
  ["a b c", [1, 2, 3]],
  ["c a b", [3, 1, 2]],
  ["a B c", [1, 2, 3]],
  ["a c", [1, 3]],
  ["a n b c", [1, 4, 2, 3]],
  ["a a b c", [1, 4, 2, 3]],
  ["b:x a c", [2, 1, 3]],
])("the names of a b c follow to %s", (after, ids) => {
  expect(idsFollow({ ops: list("a b c"), ids: [1, 2, 3] }, list(after))).toEqual(ids);
});
