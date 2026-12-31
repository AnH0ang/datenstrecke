import { expect, it } from "vitest";

import { heightAt, overlay } from "./overlay";

const line = [
  [0, 0],
  [0.5, 1],
  [1, 1],
];

it("finds the height between two points and none outside", () => {
  expect([0, 0.25, 0.5, 0.75, 1].map((x) => heightAt(line, x))).toEqual([0, 0.5, 1, 1, 1]);
  expect([heightAt(line, -0.1), heightAt(line, 1.1)]).toEqual([null, null]);
});

it("brings curves with other points onto one axis", () => {
  const short = [
    [0.5, 0.2],
    [1, 0.4],
  ];
  const rows = overlay([line, short]);
  expect(rows).toHaveLength(101);
  expect(rows[0]).toEqual({ x: 0, y0: 0, y1: null });
  expect(rows[75]?.y1).toBeCloseTo(0.3);
  // A single curve keeps the points that it has.
  expect(overlay([line])).toHaveLength(3);
});
